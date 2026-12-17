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
program = r"""
#include <cassert>
#include <chrono>
#include <vector>
using namespace std::chrono_literals;
using cec_logical_address = int;
constexpr int CECDEVICE_TV = 0, CEC_POWER_STATUS_ON = 0;
constexpr int CEC_POWER_STATUS_IN_TRANSITION_STANDBY_TO_ON = 2;
std::chrono::milliseconds elapsed{};
struct Event {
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
struct Adapter {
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
  CPeripheralCecAdapterUpdateThread() {elapsed = 0ms;}
};
""" + method + r"""
int main() {
  using Worker = CPeripheralCecAdapterUpdateThread;
  Worker stuck;
  assert(stuck.WaitReady() && stuck.m_deferTvQueries && elapsed == 15s);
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
print("CEC startup: persistent 02, normal ON, reset, interruption, AVR, no wake passed")
