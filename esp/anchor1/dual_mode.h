#pragma once
#include "Arduino.h"
#include "Preferences.h"
#include "WebServer.h"
extern bool activeBoot;
extern bool fixedBoot;
extern bool sensingBoot;
extern bool lightBoot;
extern bool hybridBoot;
extern uint8_t selectedTag;
int anchorSlot(uint8_t node);
void activeSetup(); void activeLoop();
bool readActiveMode();
bool serviceModeRestart();
void registerModeEndpoint(WebServer& server,const char* mode, uint8_t node);
