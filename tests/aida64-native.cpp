// Checks of the AIDA64 connection and of the "PC" page.
// Argument: the port of a small test server (see aida64-native.py).
#include "aida64_client.h"
#include "esphome/components/network/util.h"
#include "esphome/core/hal.h"
#include "usp_aida64_view.h"

#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <unistd.h>

using namespace esphome::usp_aida64;
namespace view = usp_aida64_view;

uint32_t fake_ms = 0;
bool fake_network = true;
uint32_t esphome::millis() { return fake_ms; }
bool esphome::network::is_connected() { return fake_network; }

/// A network that the test controls.
struct FakePort final : Port {
  Connect next = Connect::READY;
  std::string data;
  bool open = false;
  int begins = 0;
  Connect begin() override { ++begins; open = true; return Connect::PENDING; }
  Connect poll() override { return next; }
  size_t read(uint8_t *out, size_t capacity) override {
    const size_t count = data.copy(reinterpret_cast<char *>(out), capacity);
    data.erase(0, count);
    return count;
  }
  bool connected() override { return open; }
  void close() override { open = false; }
};

const std::string HEAD =
    "HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\n\r\n";

void connection() {
  FakePort port;
  Session session;
  uint32_t now = 0xFFFFF000U;  // the counter starts again during the test
  session.service(now, false, port);
  assert(session.link() == Link::OFF && port.begins == 0);
  session.service(now, true, port);
  session.service(++now, true, port);
  assert(session.link() == Link::STREAMING && !session.fresh(now));
  port.data = HEAD + "data: X|CPU_LOAD 37%{|}\n\n";
  session.service(++now, true, port);
  assert(session.fresh(now) && session.sample().values[0] == 3700);
  // Silence: the old number must not stay on the screen.
  assert(session.fresh(now + 14999) && !session.fresh(now + 15000));
  session.service(now += 15000, true, port);
  assert(session.problem() == Problem::STALE && session.sample().valid == 0);
  // The computer is off: the waits are 5, 10, 20, 30, 30 seconds.
  port.next = Connect::FAILED;
  for (uint32_t wait : {5000, 10000, 20000, 30000, 30000}) {
    const int before = port.begins;
    session.service(now + wait - 1, true, port);
    assert(port.begins == before);
    session.service(now += wait, true, port);
    assert(port.begins == before + 1);
    session.service(now, true, port);
    assert(session.link() == Link::WAITING && session.problem() == Problem::CONNECT);
  }
  // It is back; then AIDA64 asks to connect again.
  port.next = Connect::READY;
  session.service(now += 30000, true, port);
  session.service(now, true, port);
  port.data = HEAD + "data: X|FPS 60 FPS{|}\n\ndata: ReLoad\n\n";
  session.service(now, true, port);
  assert(session.problem() == Problem::RELOAD && !session.fresh(now));
  // No answer to the attempt.
  port.next = Connect::PENDING;
  session.service(now += 5000, true, port);
  session.service(now += 3000, true, port);
  assert(session.problem() == Problem::TIMEOUT);
  session.service(now, false, port);
  assert(session.link() == Link::OFF && session.problem() == Problem::NONE);
}

/// Run the real client against the test server for a moment.
bool readings_arrive(Aida64Client &client) {
  for (int step = 0; step < 300 && !client.fresh(); ++step) {
    client.loop();
    usleep(5000);
    fake_ms += 5;
  }
  return client.fresh();
}

void real_connection(uint16_t port) {
  Aida64Client client;
  client.set_enabled(true);
  client.set_address("my-computer", port);  // a name is not accepted
  assert(!client.has_address() && !readings_arrive(client));
  client.set_address("127.0.0.1", port);
  assert(readings_arrive(client));
  const auto &sample = client.session().sample();
  assert(view::whole(sample, view::CPU_LOAD) == 23);
  assert(view::whole(sample, view::DOWNLOAD) == 5000);
  fake_network = false;
  client.loop();
  assert(!client.fresh() && client.session().link() == Link::OFF);
  fake_network = true;
  assert(readings_arrive(client));
  client.set_enabled(false);
  client.loop();
  assert(!client.fresh());
  // Nobody listens on this port.
  client.set_address("127.0.0.1", 1);
  client.set_enabled(true);
  assert(!readings_arrive(client));
  assert(client.session().problem() == Problem::CONNECT);
}

void texts() {
  Aida64Sample sample;
  assert(view::text(sample, view::CPU_LOAD, " %") == "—");
  assert(view::color(sample, view::CPU_LOAD) == 0x91A8B2);
  sample.valid = 0x3FF;
  sample.values[view::CPU_LOAD] = 8960;
  sample.values[view::CPU_TEMP] = 6949;
  sample.values[view::DOWNLOAD] = 1229000;
  sample.values[view::UPLOAD] = 8512;
  sample.values[view::DRIVE_TEMP] = -150;
  assert(view::text(sample, view::CPU_LOAD, " %") == "90 %");
  assert(view::color(sample, view::CPU_LOAD) == 0xF87171);
  assert(view::color(sample, view::CPU_TEMP) == 0x5BD4A4);
  assert(view::network_and_drive(sample, 0) ==
         "Прийом: 12.0 МБ/с\nВіддача: 85 КБ/с\nДиск: -2 °C");
  assert(view::frames({30, 60, true}, 2) == "low 30 · avg. 60");
  assert(view::frames({}, 2).empty());
  const std::string off = view::status(false, false, false, Problem::NONE, 2);
  assert(off.find("Turn on") == 0);
}

void graph() {
  Aida64FpsHistory history;
  Aida64Sample sample;
  sample.valid = 1U << view::FPS;
  view::GraphPoint points[view::GRAPH_POINTS];
  assert(view::graph(history, 276, 88, points) == 0);
  sample.values[view::FPS] = 3000;
  history.update(1000, sample);
  sample.values[view::FPS] = 6000;
  history.update(4000, sample);  // two seconds are missing
  assert(view::graph(history, 276, 88, points) == 2);
  assert(points[0].y == 44 && points[1].x == 276 && points[1].y == 0);
  for (uint32_t second = 5; second < 100; ++second)
    history.update(second * 1000, sample);
  assert(view::graph(history, 276, 88, points) == 60 && points[0].x == 0);
}

void page_opens_itself() {
  view::AutoPage pages;
  constexpr int STAY = view::AutoPage::STAY;
  assert(pages.tick(false, true, false, 0, 0) == STAY);
  assert(pages.tick(true, false, false, 0, 0) == STAY);
  assert(pages.tick(true, true, true, 0, 1000) == STAY);   // a window is open
  assert(pages.tick(true, true, false, 0, 2000) == view::PAGE);
  assert(pages.tick(true, true, false, view::PAGE, 3000) == STAY);
  assert(pages.tick(true, false, false, view::PAGE, 4000) == view::HOME);
  // A short silence is not a restart of the computer.
  assert(pages.tick(true, true, false, 0, 30000) == STAY);
  assert(pages.tick(true, false, false, 0, 40000) == STAY);
  assert(pages.tick(true, false, false, 0, 100000) == STAY);
  assert(pages.tick(true, true, false, 1, 101000) == view::PAGE);
  // The owner left the page: it stays closed and Home is not forced.
  assert(pages.tick(true, true, false, 1, 102000) == STAY);
  assert(pages.tick(true, false, false, 1, 103000) == STAY);
  // The owner opened the page: it does not close by itself.
  assert(pages.tick(true, false, false, view::PAGE, 104000) == STAY);
}

int main(int argc, char **argv) {
  assert(argc == 2);
  connection();
  texts();
  graph();
  page_opens_itself();
  real_connection(static_cast<uint16_t>(std::atoi(argv[1])));
  std::puts("connection and page: ok");
}
