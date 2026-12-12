#include "usp_svitlo_channel_status.h"
#include <iostream>
#include <stdexcept>
#include <string>
using namespace usp_svitlo_status;
unsigned checks=0;
void ck(bool ok,const char*name){
  if(!ok)throw std::runtime_error(name);
  ++checks;std::cout<<"PASS "<<name<<'\n';
}
int main(){
  ck(decode(R"({"status":{"id":0}})")==Channel::Waiting,"waiting");
  ck(decode(R"({"status":{"id":1}})")==Channel::On,"on");
  ck(decode(R"({"status":{"id":2}})")==Channel::Off,"off");
  ck(decode(R"({"status":{"id":3}})")==Channel::Paused,"paused");
  ck(decode(R"({"status":{"id":4}})")==Channel::Recovering,"recovering");
  ck(decode(R"({"status":{"id":5}})")==Channel::Unknown,"unknown id");
  ck(decode(R"({"status":{"id":-1}})")==Channel::Unknown,"negative id");
  ck(decode(R"({"status":{"id":"1"}})")==Channel::Unknown,"string rejected");
  ck(decode(R"({"status":{"id":true}})")==Channel::Unknown,"boolean rejected");
  ck(decode(R"({"status":{"id":1.2}})")==Channel::Unknown,"fraction rejected");
  ck(decode(R"({"status":{"id":null}})")==Channel::Unknown,"null rejected");
  ck(decode(R"({"status":1})")==Channel::Unknown,"wrong status type");
  ck(decode(R"({"id":1})")==Channel::Unknown,"missing status");
  ck(decode(R"({"status":{}})")==Channel::Unknown,"missing id");
  ck(decode(R"({"status":{"id":1,"id":2}})")==Channel::Unknown,"duplicate id");
  ck(decode(R"({"status":{"id":1},"status":{"id":2}})")==Channel::Unknown,"duplicate status");
  ck(decode(R"({"status":{"i\u0064":1}})")==Channel::Unknown,"escaped key fail closed");
  ck(decode(R"({"status":{"id":1},"other":"safe"})")==Channel::On,"extra fields");
  ck(decode("{")==Channel::Unknown,"malformed");
  ck(decode("")==Channel::Unknown,"empty");
  ck(decode(std::string(2049,' '))==Channel::Unknown,"oversized");
  ck(decode(R"([{"status":{"id":1}}])")==Channel::Unknown,"array root");
  std::cout<<"CHECKS="<<checks<<'\n';
}
