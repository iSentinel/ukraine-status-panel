#include "usp_shelly_phase_text.h"
#include <iostream>
#include <stdexcept>
#include <limits>
struct Phase {
  bool valid{false}, meter_error{false}, warning{false};
  float voltage{NAN}, act_power{NAN}, freq{NAN};
};
using namespace usp_shelly_phase_text;
void check(bool ok, const char *name) {
  if (!ok) throw std::runtime_error(name);
  std::cout << "PASS " << name << '\n';
}
int main(int argc,char **) {
  const Phase live{true,false,false,218,300,50};
  const Phase dead{true,false,false,0,0,NAN};
  const Phase bad_volts{true,false,false,NAN,300,50};
  const Phase bad_power{true,false,false,218,NAN,50};
  const Phase inf_power{true,false,true,218,INFINITY,50};
  const std::array<Phase,3> phases{live,dead,Phase{}};
  if (argc == 2) {
    std::cout << headline(0,bad_volts) << '\n';
    std::cout << headline(0,bad_power) << '\n';
    return 0;
  }
  check(headline(0,live)=="L1 218.0 V · 300 W","live headline");
  check(headline(2,Phase{})=="L3 -- V","missing phase");
  check(detail(phases,0,false)=="L1 218 · L2 0! · L3 -- V · 50.00 Hz","three phase");
  check(detail(phases,0,true)=="50.00 Hz","one phase");
  check(detail(phases,1,true)=="-- Hz","dead frequency");
  check(volts(dead)=="0!","dead voltage");
  check(headline(0,bad_volts)=="L1 -- V","nan voltage");
  check(headline(0,bad_power)=="L1 218.0 V · -- W","nan power");
  check(headline(0,inf_power)=="L1 218.0 V · -- W !","infinite power");
  check(headline(3,live)=="-- V","invalid index");
  check(headline(std::numeric_limits<size_t>::max(),live)=="-- V","max index");
  check(detail(phases,3,true)=="-- Hz","invalid one phase");
  check(detail(phases,3,false)=="L1 218 · L2 0! · L3 -- V · -- Hz","invalid three phase");
  check(detail(phases,std::numeric_limits<size_t>::max(),true)=="-- Hz","max selection");
}
