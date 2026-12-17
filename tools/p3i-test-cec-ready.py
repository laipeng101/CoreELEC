#!/usr/bin/env python3
"""Exercise Kodi's patched wait loop with a deterministic clock and bus."""
from pathlib import Path
import subprocess
import sys
import tempfile

source = (Path(sys.argv[1]) / "xbmc/peripherals/devices/PeripheralCecAdapter.cpp").read_text()
begin = source.index("bool CPeripheralCecAdapterUpdateThread::WaitReady(")
method = source[begin:source.index("\n}", begin) + 2]
method = method.replace("std::chrono::steady_clock::now()", "elapsed")
start = source.index("  if (command->initiator == CECDEVICE_TV)", source.index("void CPeripheralCecAdapter::CecCommand("))
callback = source[start:source.index("  if (adapter->m_bIsReady)", start)]
begin = source.index("  {\n    std::unique_lock<CCriticalSection> inputLock(")
ready = source[begin:source.index("  return true;", begin)].replace("std::chrono::steady_clock::now()", "elapsed")
begin = source.index("    if (m_deferTvQueries)", source.index("void CPeripheralCecAdapterUpdateThread::Process("))
resume = source[begin:source.index("    // update received", begin)]
begin = source.index("  const auto address = m_lastActivated.load();")
persist = source[begin:source.index("  UnregisterDevice();", begin)]
assert source.index("m_lastActivated = CECDEVICE_UNKNOWN;") < source.index("m_cecAdapter = CECInitialise(")
standby = source[source.index("void CPeripheralCecAdapter::ProcessStandbyDevices("):]
assert standby.index("DiscardQueuedKeys();") < standby.index("m_bGoingToStandby = true;")
begin = source.index("void CPeripheralCecAdapter::DiscardQueuedKeys(")
discard = source[source.index("{", begin):source.index("\n}", begin) + 2]
push = source.index("void CPeripheralCecAdapter::PushCecKeypress(const CecButtonPress& key)")
begin = source.index("  if (m_discardedPress &&", push)
release = source[begin:source.index("  // avoid the queue", begin)]
program = r"""
#include <algorithm>
#include <atomic>
#include <mutex>
using CCriticalSection = std::recursive_mutex;
#include <cassert>
#include <chrono>
#include <vector>
using namespace std::chrono_literals;
using cec_logical_address = int;
constexpr int CECDEVICE_TV = 0, CEC_POWER_STATUS_ON = 0;
constexpr int CEC_POWER_STATUS_IN_TRANSITION_STANDBY_TO_ON = 2;
std::chrono::milliseconds elapsed{};
struct Event {
  bool signaled = false;
  void Set() { signaled = true; }
  int stopAt = 0;
  bool Wait(std::chrono::milliseconds delay) {
    elapsed += delay;
    assert(elapsed <= 60s);
    return stopAt && elapsed >= std::chrono::seconds(stopAt);
  }
};
struct Configuration {
  struct {int primary = 0; bool IsEmpty() const {return primary < 0;}} wakeDevices;
};
constexpr int CECDEVICE_BROADCAST = 15, CEC_OPCODE_REPORT_POWER_STATUS = 0x90;
constexpr int CEC_OPCODE_USER_CONTROL_PRESSED = 0x44, CEC_OPCODE_STANDBY = 0x36;
constexpr int CEC_OPCODE_SET_STREAM_PATH = 0x86, CEC_OPCODE_ROUTING_CHANGE = 0x80;
struct Params {
  int size;
  int data[4];
  int operator[](int i) const { assert(i >= 0 && i < size); return data[i]; }
};
struct Command { int initiator, destination, opcode; Params parameters; };
struct Adapter {
  CCriticalSection m_critSection;
  bool m_bIsReady = false, m_inputReady = false;
  struct Key { std::chrono::milliseconds received; int iButton = 1; unsigned iDuration = 0; };
  std::vector<Key> m_buttonQueue;
  struct { int iButtonRepeatRateMs = 0; } m_configuration;
  int m_discardedPress = 0;
  void DiscardQueuedKeys(std::chrono::milliseconds cutoff = std::chrono::milliseconds::max())
""" + discard + r"""
  void push(Key key) {
""" + release + r"""
    m_buttonQueue.push_back(key);
  }
  int names = 0;
  void GetDeviceOSDName(int) { ++names; }
  bool active = true, confirmed = false, saved = false;
  bool IsActiveSource(int) const { return active; }
  bool IsLibCECActiveSource() const { return confirmed; }
  void SaveCecSource(bool value) { saved = value; }
  void close() {
    constexpr int CECDEVICE_UNKNOWN = -1;
    std::atomic<int> m_lastActivated{1};
""" + persist + r"""
  }
  bool m_tvResponsive = false;
  bool m_bStop = false, activate = true;
  Adapter *m_cecAdapter = this;
  int calls = 0;
  bool GetSettingBool(const char*) {return activate;}
  std::vector<int> reports;
  int GetDevicePowerStatus(int device) {
    ++calls;
    assert(device == (activate ? 0 : 5));
    return calls <= int(reports.size()) ? reports[calls - 1] : 2;
  }
};
struct CPeripheralCecAdapterUpdateThread {
  Adapter device;
  Adapter* m_adapter = &device;
  bool m_bStop = false, m_deferTvQueries = false;
  Configuration m_configuration;
  Event m_event;
  bool WaitReady();
  CCriticalSection m_critSection;
  bool m_bIsUpdating = true, m_bNextConfigurationScheduled = false;
  Configuration m_nextConfiguration;
  int audio = 0, language = 0;
  std::atomic<bool> m_audioControlRefreshPending{false};
  void UpdateMenuLanguage() { ++language; }
  void UpdateAudioSystemStatus() { ++audio; }
  void ready() {
""" + ready + r"""
  }
  void resume() {
""" + resume + r"""
  }
  CPeripheralCecAdapterUpdateThread() {elapsed = 0ms;}
};
""" + method + r"""
void receive(Adapter* adapter, const Command* command) {
""" + callback + r"""
}
int main() {
  Adapter keys;
  keys.push({1ms, 2, 0});
  keys.DiscardQueuedKeys();
  keys.push({125ms, 2, 124});
  assert(keys.m_buttonQueue.empty());
  keys.push({200ms, 2, 0});
  assert(keys.m_buttonQueue.size() == 1);
  keys.DiscardQueuedKeys();
  keys.push({250ms, 2, 0});
  assert(keys.m_buttonQueue.size() == 1 && !keys.m_discardedPress);
  Adapter tv;
  auto send = [&](Command frame) {
    receive(&tv, &frame);
    return tv.m_tvResponsive;
  };
  assert(!send({0, 1, 0x90, {1, {2}}}));
  assert(!send({0, 1, 0x8f, {0, {}}}));
  assert(!send({5, 15, 0x86, {2, {32, 0}}}));
  assert(!send({0, 15, 0x86, {1, {32}}}));
  assert(!send({0, 15, 0x86, {2, {255, 255}}}));
  assert(send({0, 15, 0x86, {2, {32, 0}}}));
  assert(!send({0, 15, 0x36, {0, {}}}));
  assert(send({0, 15, 0x80, {4, {16, 0, 32, 0}}}));
  assert(!send({0, 1, 0x90, {1, {1}}}));
  assert(send({0, 1, 0x44, {1, {3}}}));
  assert(!send({0, 1, 0x90, {1, {2}}}));
  assert(send({0, 1, 0x90, {1, {0}}}));
  using Worker = CPeripheralCecAdapterUpdateThread;
  Worker stuck;
  assert(stuck.WaitReady() && stuck.m_deferTvQueries && elapsed == 15s);
  stuck.device.m_buttonQueue = {{1s}, {14900ms}};
  stuck.m_bNextConfigurationScheduled = true;
  stuck.m_nextConfiguration.wakeDevices.primary = 5;
  stuck.ready();
  assert(stuck.device.m_inputReady && !stuck.device.m_bIsReady);
  assert(!stuck.device.m_discardedPress);
  assert(stuck.device.m_buttonQueue.size() == 1 && stuck.device.m_buttonQueue.front().received == 14900ms);
  assert(!stuck.m_bIsUpdating && !stuck.m_bNextConfigurationScheduled && stuck.m_event.signaled);
  assert(stuck.m_configuration.wakeDevices.primary == 5);
  Command avrStandby{5,15,0x36,{0,{}}};
  receive(&stuck.device, &avrStandby);
  stuck.resume();
  assert(!stuck.device.m_bIsReady && !stuck.audio && !stuck.language);
  Command select{0,15,0x86,{2,{32,0}}};
  Command off{0,15,0x36,{0,{}}};
  receive(&stuck.device, &select);
  receive(&stuck.device, &off);
  stuck.resume();
  assert(!stuck.device.m_bIsReady && !stuck.audio && !stuck.language);
  receive(&stuck.device, &select);
  stuck.resume();
  stuck.resume();
  assert(stuck.device.m_bIsReady && stuck.audio == 1 && stuck.language == 1 && stuck.device.names == 1);
  tv.close();
  assert(!tv.saved);
  tv.confirmed = true;
  tv.close();
  assert(tv.saved);
  tv.active = false;
  tv.close();
  assert(!tv.saved);
  Worker normal;
  normal.device.reports = {2, 2, 0};
  assert(normal.WaitReady() && !normal.m_deferTvQueries && elapsed == 2s);
  Worker reset;
  reset.device.reports = {2, 2, 1, 3, 255};
  assert(reset.WaitReady() && reset.m_deferTvQueries && elapsed == 20s);
  Worker stop;
  stop.m_event.stopAt = 3;
  assert(!stop.WaitReady() && !stop.m_deferTvQueries);
  Worker avr;
  avr.device.activate = false;
  avr.m_configuration.wakeDevices.primary = 5;
  avr.m_event.stopAt = 21;
  assert(!avr.WaitReady() && !avr.m_deferTvQueries);
  Worker disabled;
  disabled.device.activate = false;
  disabled.m_configuration.wakeDevices.primary = -1;
  assert(disabled.WaitReady() && !disabled.device.calls);
}
"""
with tempfile.TemporaryDirectory() as tmp:
    exe = str(Path(tmp) / "wait")
    subprocess.run(["g++", "-std=c++17", "-Wall", "-Werror", "-x", "c++", "-", "-o", exe],
                   input=program, text=True, check=True)
    subprocess.run([exe], timeout=5, check=True)
print("CEC startup: persistent 02, normal ON, reset, interruption, AVR, no wake and TV recovery passed")
