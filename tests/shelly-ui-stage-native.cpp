#include "shelly_ui_stage.h"

#include <cassert>
#include <iostream>

using namespace usp_shelly_stage;

void verify_unconfigured() {
  const UiSettings blank{};
  const Identity em50 = parse_identity(
      R"({"gen":2,"model":"SPEM-002CEBEU50"})");
  assert(!ui_request(blank, em50, true).valid);
  assert(!ui_request(UiSettings{"Pro EM-50","EM1","", "Channel 0",
      "None",true}, em50, true).valid);
}

void verify_em50() {
  const auto device = parse_identity(
      R"({"gen":2,"model":"SPEM-002CEBEU50"})");
  UiSettings selection{"Pro EM-50","EM1","shelly.lan",
                       "Channel 1","None",true};
  const auto request = ui_request(selection, device, true);
  assert(request.valid && request.rpc_path ==
         "/rpc/EM1.GetStatus?id=1");
  assert(!ui_request(selection, device, false).valid);
  selection.channel = "Channel 2";
  assert(!ui_request(selection, device, true).valid);
  selection.channel = "Channel 0";
  selection.phase = "A";
  assert(!ui_request(selection, device, true).valid);
}

void verify_triphasic() {
  const auto device = parse_identity(
      R"({"gen":2,"model":"SPEM-003CEBEU","profile":"triphase"})");
  UiSettings selection{"Pro 3EM","Triphase","192.0.2.20",
                       "None","B",true};
  auto request = ui_request(selection, device, true);
  assert(request.valid && request.phase == 1);
  selection.phase = "None";
  assert(!ui_request(selection, device, true).valid);
  selection.phase = "B";
  selection.profile = "EM1";
  assert(!ui_request(selection, device, true).valid);
}

void verify_other_models() {
  const auto mono = parse_identity(
      R"({"gen":2,"model":"SPEM-003CEBEU","profile":"monophase"})");
  const UiSettings sel{"Pro 3EM","EM1","shelly.lan",
                       "Channel 2","None",true};
  assert(ui_request(sel, mono, true).valid);
  const UiSettings blocked{"Pro 3EM 3CT63","Triphase","shelly.lan",
                           "None","B",true};
  assert(!ui_request(blocked, mono, true).valid);
  assert(!ui_request(UiSettings{"Unconfigured","Unconfigured","",
      "None","None",false}, mono, true).valid);
}

int main() {
  verify_unconfigured();
  verify_em50();
  verify_triphasic();
  verify_other_models();
  std::cout << "SHELLY_UI_STAGE_NATIVE=PASS model profile phase channel\n";
}
