#!/usr/bin/env python3
"""Exercise patched libCEC activation and routing with deterministic bus completions."""
import os
from pathlib import Path
import subprocess
import sys


def body(source, name):
    start = source.index(name)
    end = source.index('{', start) + 1
    depth = 1
    while depth:
        depth += (source[end] == '{') - (source[end] == '}')
        end += 1
    return source[start:end] + '\n'


root, out = map(Path, sys.argv[1:])
src = root / 'src/libcec'
impl = src / 'implementations'
header = (impl / 'CECCommandHandler.h').read_text()
commands = (impl / 'CECCommandHandler.cpp').read_text()
devices = (src / 'devices/CECBusDevice.cpp').read_text()
client = (src / 'CECClient.cpp').read_text()
auto_apply = body(client, 'bool CCECClient::ApplyPhysicalAddress(')
auto_apply = auto_apply[auto_apply.index('if (AutodetectPhysicalAddress())'):auto_apply.index('// use the base device')]
assert 'ApplyPhysicalAddress(configuration, primary)' in body(client, 'bool CCECClient::SetConfiguration(')
cpp = out / 'activation.cpp'
binary = out / 'activation'
cpp.write_text(r"""
#include <cassert>
#include <functional>
#include <iostream>
#include <vector>
#include "cectypes.h"
#include "platform/threads/mutex.h"
using namespace CEC;
static int64_t now = 100;
static int64_t GetTimeMs() { return now; }
#define LIB_CEC this
#define AddLog(...) noop()
#define COMMAND_HANDLED 0xff
struct Endpoint { void noop() {} };
struct CCECBusDevice;
using CECDEVICEVEC = std::vector<CCECBusDevice*>;
struct Bus {
  CCECBusDevice *tv, *source;
  bool CECInitialised() { return true; }
  void SetActiveSource(bool, bool) {}
  CCECBusDevice* GetTV() { return tv; }
  CCECBusDevice* GetDevice(cec_logical_address) { return tv; }
  Bus* GetDevices() { return this; }
  void Get(CECDEVICEVEC& devices) { devices.push_back(source); }
  void GetLibCECControlled(CECDEVICEVEC& devices) { Get(devices); }
};
struct CCECAudioSystem {
  bool TransmitSetSystemAudioMode(cec_logical_address, bool) { return true; }
};
struct Client { void SourceDeactivated(cec_logical_address) {} };
using CECClientPtr = Client*;

struct CCECCommandHandler : Endpoint {
  CCECBusDevice* m_busDevice;
  Bus* m_processor;
  bool m_bHandlerInited = false, allowed = true, ack = true;
  int announcements = 0;
  std::function<void()> duringWrite;
  cec_vendor_id m_vendorId = CEC_VENDOR_UNKNOWN;
  int64_t m_iActiveSourcePending = 0;
""" + header[header.index('uint64_t           m_sourceGeneration'):header.index('int64_t            m_iPowerStatusRequested;')]
    + body(header, 'static bool HasSpecificHandler(')
    + body(header, 'virtual bool ActiveSourcePending(')
    + r"""
  cec_vendor_id GetVendorId() { return m_vendorId; }
  bool SourceSwitchAllowed() { return allowed; }
  bool TransmitStandby(cec_logical_address, cec_logical_address) { return true; }
  void VendorPreActivateSourceHook() {}
  CCECBusDevice* GetDeviceByPhysicalAddress(uint16_t pa) {
    return pa == 0x2000 ? m_busDevice : m_processor->tv;
  }
  bool TransmitActiveSource(cec_logical_address, uint16_t, bool) {
    ++announcements;
    auto hook = duringWrite;
    duringWrite = nullptr;
    if (hook) hook();
    return ack;
  }
  bool ActivateSource(bool delayed = false);
  void ScheduleActivateSource(uint64_t);
  int HandleSetStreamPath(const cec_command&);
};

struct CCECBusDevice : Endpoint {
  Bus* m_processor;
  CCECCommandHandler* m_handler;
  CMutex m_mutex;
  bool m_bActiveSource = false, local = false;
  int wakes = 0;
  cec_logical_address m_iLogicalAddress = CECDEVICE_RECORDINGDEVICE1;
  uint16_t m_iPhysicalAddress = 0x2000;
  cec_power_status m_powerStatus = CEC_POWER_STATUS_ON;
  cec_vendor_id m_vendor = static_cast<cec_vendor_id>(0x00ec0a);
  cec_vendor_id GetCurrentVendorId() { return m_vendor; }
  cec_power_status GetCurrentPowerStatus() { return m_powerStatus; }
  void SetPowerStatus(cec_power_status p) { m_powerStatus = p; }
  cec_bus_device_status GetStatus() { return CEC_DEVICE_STATUS_PRESENT; }
  bool IsActiveSource() { return m_bActiveSource; }
  bool IsHandledByLibCEC() { return local; }
  void SetMenuState(cec_menu_state) {}
  void TransmitMenuState(cec_logical_address, bool) {}
  CCECAudioSystem* AsAudioSystem() { return nullptr; }
  cec_logical_address GetLogicalAddress() { return m_iLogicalAddress; }
  void PowerOn(cec_logical_address) { ++wakes; }
  void MarkAsActiveSource() { m_bActiveSource = true; }
  bool GetCurrentConfiguration(libcec_configuration* config) { config->bAutoWakeAVR = 1; return true; }
  bool IsPresent() { return true; }
  int avrRequests = 0;
  void SystemAudioModeRequest() {
    ++avrRequests;
    assert(m_handler->ActiveSourcePending());
  }
  bool ActivateSource(uint64_t delay = 0);
  CECClientPtr GetClient() { return nullptr; }
  bool HasValidPhysicalAddress() { return m_iPhysicalAddress != CEC_INVALID_PHYSICAL_ADDRESS; }
  void SetActiveSourceSent(bool) {}
  uint16_t GetCurrentPhysicalAddress() { return m_iPhysicalAddress; }
  void GetVendorId(cec_logical_address) {}
  bool Standby(cec_logical_address);
  void MarkBusy() {}
  void MarkReady() {}
  void MarkAsInactiveSource(bool unregistered = false);
  bool TransmitActiveSource(bool);
};
struct Configuration : Endpoint {
  CMutex m_mutex;
  struct {uint16_t iPhysicalAddress = 0x2000;} m_configuration;
  int changes = 0;
  bool AutodetectPhysicalAddress() { return true; }
  void SetDevicePhysicalAddress(uint16_t) { ++changes; }
  bool apply(CCECBusDevice* runningPrimary) {
""" + auto_apply + r"""
    return false;
  }
};
""" + body(devices, 'bool CCECBusDevice::ActivateSource(')
    + body(devices, 'bool CCECBusDevice::Standby(')
    + body(commands, 'bool CCECCommandHandler::ActivateSource(')
    + body(commands, 'void CCECCommandHandler::ScheduleActivateSource(')
    + body(commands, 'int CCECCommandHandler::HandleSetStreamPath(')
    + body(devices, 'void CCECBusDevice::MarkAsInactiveSource(')
    + body(devices, 'bool CCECBusDevice::TransmitActiveSource(')
    + r"""
int main() {
  CCECBusDevice tv, source;
  Bus bus{&tv, &source};
  CCECCommandHandler h;
  source.local = source.m_bActiveSource = true;
  source.m_handler = &h;
  source.m_processor = h.m_processor = &bus;
  h.m_busDevice = &source;
  assert(!h.HasSpecificHandler(tv.m_vendor));
  assert(h.ActivateSource() && tv.wakes == 0);

  // A scheduled first wake must still work, even with a synthetic 0x02.
  tv.m_powerStatus = CEC_POWER_STATUS_IN_TRANSITION_STANDBY_TO_ON;
  h.ack = false;
  h.ScheduleActivateSource(500);
  now += 500;
  assert(!h.ActivateSource(true));
  assert(tv.wakes == 1 && h.announcements == 2);
  for (int wait : {1000, 2000, 4000}) {
    int before = h.announcements;
    now += wait - 1;
    assert(!h.ActivateSource(true) && h.announcements == before);
    ++now;
    assert(!h.ActivateSource(true) && h.announcements == before + 1);
  }
  now += 60000;
  assert(!h.ActivateSource(true) && h.announcements == 5 && tv.wakes == 1);
  assert(h.ActiveSourcePending() && h.m_iActiveSourcePending == 0);
  assert(tv.m_powerStatus == CEC_POWER_STATUS_IN_TRANSITION_STANDBY_TO_ON);

  // A direct reply can confirm the source after exhaustion.
  h.ack = true;
  assert(source.TransmitActiveSource(true) && !h.ActiveSourcePending());
  h.ack = false;
  assert(!h.ActivateSource() && tv.wakes == 2);
  assert(h.m_iActiveSourcePending == now + 1000);
  cec_command route;
  route.initiator = CECDEVICE_TV;
  route.parameters.PushBack(0x10);
  route.parameters.PushBack(0);
  h.HandleSetStreamPath(route);
  assert(!source.IsActiveSource() && !h.ActiveSourcePending());
  now += 2000;
  h.ack = true;
  route.parameters.data[0] = 0x20;
  assert(h.HandleSetStreamPath(route) == COMMAND_HANDLED);
  assert(source.IsActiveSource() && !h.ActiveSourcePending() && tv.wakes == 2);
  assert(tv.GetCurrentPowerStatus() == CEC_POWER_STATUS_ON);

  // The old transport completion must neither re-arm after cancellation
  // nor overwrite the deadline of a later request.
  h.ack = false;
  h.duringWrite = [&] { source.MarkAsInactiveSource(); };
  assert(!h.ActivateSource() && !h.ActiveSourcePending());
  source.MarkAsActiveSource();
  for (bool result : {true, false}) {
    h.ack = result;
    h.duringWrite = [&] { h.ScheduleActivateSource(250); };
    h.ActivateSource();
    assert(h.m_iActiveSourcePending == now + 250);
  }
  now += 250;
  h.ack = true;
  assert(h.ActivateSource(true) && !h.ActiveSourcePending());

  source.m_iPhysicalAddress = CEC_INVALID_PHYSICAL_ADDRESS;
  assert(!h.ActivateSource() && !h.m_iActiveSourcePending);
  now += 60000;
  assert(!h.ActivateSource(true) && h.ActiveSourcePending());
  source.m_iPhysicalAddress = 0x2000;
  assert(h.ActivateSource() && !h.ActiveSourcePending());

  Configuration config;
  assert(config.apply(nullptr) && config.changes == 1);
  assert(config.apply(&source) && config.changes == 1);
  config.m_configuration.iPhysicalAddress = 0x3000;
  assert(config.apply(&source) && config.changes == 2);

  // An old reply must not confirm an activation for the new route.
  h.duringWrite = [&] {
    source.MarkAsInactiveSource();
    source.m_iPhysicalAddress = 0x3000;
    source.MarkAsActiveSource();
    h.ack = false;
    assert(!h.ActivateSource());
    h.ack = true;
  };
  assert(source.TransmitActiveSource(true));
  assert(h.ActiveSourcePending() && h.m_iActiveSourcePending == now + 1000);
  now += 1000;
  assert(h.ActivateSource(true) && !h.ActiveSourcePending());

  CCECCommandHandler tvHandler;
  tv.m_handler = &tvHandler;
  tv.m_processor = &bus;
  tv.m_iLogicalAddress = CECDEVICE_TV;
  assert(tv.Standby(source.m_iLogicalAddress));
  assert(tv.GetCurrentPowerStatus() == CEC_POWER_STATUS_UNKNOWN);
  assert(h.ActivateSource() && tv.wakes == 3);
  tv.SetPowerStatus(CEC_POWER_STATUS_ON);

  assert(source.avrRequests > 0);
  CCECBusDevice receiver;
  receiver.m_handler = &tvHandler;
  receiver.m_processor = &bus;
  receiver.m_iLogicalAddress = CECDEVICE_AUDIOSYSTEM;
  assert(receiver.Standby(source.m_iLogicalAddress));
  assert(tv.GetCurrentPowerStatus() == CEC_POWER_STATUS_ON);
  receiver.m_iLogicalAddress = CECDEVICE_BROADCAST;
  assert(receiver.Standby(source.m_iLogicalAddress));
  assert(tv.GetCurrentPowerStatus() == CEC_POWER_STATUS_UNKNOWN);
  tv.SetPowerStatus(CEC_POWER_STATUS_ON);

  // Vendor-specific handlers keep their wake and settling behavior.
  tv.m_vendor = CEC_VENDOR_PHILIPS;
  assert(h.ActivateSource() && tv.wakes == 4);
  h.allowed = false;
  assert(!h.ActivateSource());
  for (int i = 0; i < 5; ++i) {
    now += 1000;
    assert(!h.ActivateSource(true) && h.m_iActiveSourcePending == now + 1000);
  }
  h.allowed = true;
  now += 1000;
  assert(h.ActivateSource(true) && !h.ActiveSourcePending());
  std::cout << "libCEC activation, routing, cancellation and retry checks passed\n";
}
""")
subprocess.run([os.environ.get('CXX', 'c++'), '-std=c++11', '-Wall', '-Wextra', '-pthread',
                '-I' + str(src), '-I' + str(root / 'include'), str(cpp), '-o', str(binary)],
               check=True, timeout=60)
subprocess.run([str(binary)], check=True, timeout=10)
