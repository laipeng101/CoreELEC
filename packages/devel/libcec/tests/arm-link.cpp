// Cross-link only. This probe never opens a CEC adapter.
#include <libcec/cec.h>

int main()
{
  CEC::libcec_configuration config{};
  CEC::ICECAdapter* adapter = CECInitialise(&config);
  if (!adapter)
    return 1;

  const bool hasInfo = adapter->GetLibInfo() != nullptr;
  CECDestroy(adapter);
  return hasInfo ? 0 : 1;
}
