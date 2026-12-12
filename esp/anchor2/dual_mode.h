#pragma once
#include "Arduino.h"
#include "Preferences.h"
#include "WebServer.h"
extern bool activeBoot;
void activeSetup(); void activeLoop();
bool readActiveMode();
bool serviceModeRestart();
void registerModeEndpoint(WebServer& server,const char* mode);
