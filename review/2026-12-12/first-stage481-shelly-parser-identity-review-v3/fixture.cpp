
#include <iostream>
#include <stdexcept>
void check(bool ok,const char *name) {
  if(!ok) throw std::runtime_error(name);
  std::cout<<"PASS "<<name<<'\n';
}
std::string phase(char p,const char *v,const char *f,const std::string &extra="") {
  const std::string id(1,p);
  return ",\""+id+"_voltage\":"+v+",\""+id+"_freq\":"+f+
    ",\""+id+"_current\":0.1,\""+id+"_act_power\":5"+extra;
}
std::string body(const std::string &fields) {return "{\"id\":0"+fields+"}";}
int main(int argc,char **) {
  auto a=phase('a',"220","50");
  auto b=phase('b',"221","50");
  auto c=phase('c',"222","50");
  std::array<EmPhase,3> x{};
  if(argc>1) {
    std::cout<<"PARTIAL="<<parse_three_phase(body(a+c),&x)<<"\n";
    std::cout<<"ZERO="<<parse_three_phase(body(a+phase('b',"0","null")+c),&x)<<"\n";
    std::cout<<"NUL_SUFFIX="<<parse_three_phase(body(a+b+c+R"(,"errors":["phase_sequence\u0000unexpected"])"),&x)<<"\n";
    return 0;
  }
  check(parse_three_phase(body(a+b+c),&x)&&x[0].valid&&x[1].valid&&x[2].valid,"all valid");
  check(parse_three_phase(body(a+c),&x)&&x[0].valid&&!x[1].valid&&x[2].valid&&std::isnan(x[1].voltage),"missing B");
  check(parse_three_phase(body(a+phase('b',"0","null")+c),&x)&&x[1].valid&&x[1].voltage==0&&std::isnan(x[1].freq),"zero null frequency");
  check(parse_three_phase(body(a+phase('b',"0","0")+c),&x)&&x[1].valid&&std::isnan(x[1].freq),"zero zero frequency");
  check(parse_three_phase(body(a+phase('b',"220","null")+c),&x)&&!x[1].valid&&x[0].valid,"live missing frequency");
  check(parse_three_phase(body(a+phase('b',"49.9","null")+c),&x)&&x[1].valid,"below threshold");
  check(parse_three_phase(body(a+phase('b',"50","null")+c),&x)&&!x[1].valid,"threshold");
  check(parse_three_phase(body(a+phase('b',"null","50")+c),&x)&&!x[1].valid&&!x[1].meter_error,"null voltage");
  check(parse_three_phase(body(a+phase('b',"-1","50")+c),&x)&&!x[1].valid,"negative voltage");
  check(parse_three_phase(body(a+phase('b',"301","50")+c),&x)&&!x[1].valid,"high range");
  check(parse_three_phase(body(a+phase('b',"220","50",R"(,"b_errors":["fault"])")+c),&x)&&!x[1].valid&&x[1].meter_error&&x[2].valid,"phase fault");
  check(parse_three_phase(body(a+b+c+R"(,"errors":["phase_sequence"])"),&x)&&x[0].warning&&x[1].warning&&x[2].warning,"order warning");
  check(!parse_three_phase(body(a+b+c+R"(,"errors":["ct_type_not_set"])"),&x),"global fault");
  check(x[0].valid&&x[0].warning&&x[0].voltage==220,"reject preserves output");
  check(!parse_three_phase(body(a+b+c+R"(,"errors":"phase_sequence")"),&x),"wrong error type");
  check(!parse_three_phase(body(a+b+c+R"(,"errors":["phase_sequence","fault"])"),&x),"mixed global errors");
  check(!parse_three_phase(body(a+b+c+R"(,"errors":["phase_sequence\u0000unexpected"])"),&x),"NUL suffix");
  check(!parse_three_phase(body(a+b+c+R"(,"errors":["phase_sequence\u0000"])"),&x),"NUL terminator");
  check(!parse_three_phase(body(a+b+c+R"(,"errors":["phase_sequence_extra"])"),&x),"ordinary suffix");
  check(parse_three_phase(body(a+b+c+R"(,"errors":["phase_sequenc\u0065"])"),&x)&&x[0].warning,"escaped exact value");
  check(!parse_three_phase(body(a+a+c),&x),"duplicate key");
  check(!parse_three_phase(body(""),&x),"all missing");
  check(!parse_three_phase("{",&x),"malformed");
  check(!parse_three_phase(std::string(2049,' '),&x),"size bound");
  check(!verified_identity(R"({"model":"SPEM-002CEBEU50","gen":2})"),"wrong model");
  check(verified_identity(R"({"model":"SPEM-003CEBEU63","gen":2})"),"correct model");
  check(!verified_identity(R"({"model":"SPEM-003CEBEU63\u0000unexpected","gen":2})"),"model NUL suffix");
  check(!verified_identity(R"({"model":"SPEM-003CEBEU63\u0000","gen":2})"),"model NUL terminator");
  check(!verified_identity(R"({"model":"SPEM-003CEBEU63extra","gen":2})"),"model ordinary suffix");
  check(verified_identity(R"({"model":"SPEM-003CEBEU6\u0033","gen":2})"),"model escaped exact");
}
