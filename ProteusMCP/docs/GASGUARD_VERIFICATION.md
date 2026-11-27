# STM32F103 verification on Proteus 8.6

The GasGuard demonstration uses Proteus 8.6 SP2 (build 23525), an STM32F103C6, and firmware compiled
externally with Keil. Work started from an empty Schematic Capture project. The MCP tools imported
parts and wired the schematic. Proteus compiled the native netlist and simulated the resulting project.

![GasGuard circuit running in Proteus](evidence/gasguard-8.6.png)

- The native netlist contained 31 devices and 25 shared nets. Fifteen required pin pairs were connected
  by continuous wires. The flyback diode cathode was connected to the positive relay supply.
- ADC input changes produced SAFE, WARN, and ALARM over the virtual serial terminal. The yellow LED
  flashed in WARN. ALARM powered the buzzer circuit and released the relay. Lowering the input kept the
  valve closed until CONFIRM was pressed. Pressing TEST temporarily activated the alarm outputs.
- Native loads, component animation, and GPIO behavior were checked separately. A HEX load log confirms
  that Proteus read the program bytes.
- Independent watchdog reset remained unverified in this installation. Native HEX testing reached a
  CM3.DLL access violation at reset, and an equivalent ELF run stalled near reset.

This repository contains the MCP code and the screenshot. Bring an empty or existing project, your
firmware, and your locally installed Proteus libraries to reproduce the workflow on another machine.
