#include <Arduino.h>
#include <HX711.h>
#include <Wire.h>

namespace {
constexpr uint8_t VALVES[] = {25, 26, 27, 32};
constexpr uint8_t PUMP = 33;
constexpr uint8_t ADC = 0x48;
constexpr uint8_t HX_DATA = 19;
constexpr uint8_t HX_CLOCK = 18;
constexpr uint32_t WATCHDOG_MS = 1800;
constexpr uint32_t VALVE_SETTLE_MS = 400;
constexpr uint32_t SENSOR_PERIOD_MS = 100;
constexpr uint32_t MAX_MASS_AGE_MS = 750;

HX711 scale;
bool armed = false;
bool pump_on = false;
uint8_t mask = 0;
int upstream = 0, downstream = 0;
int upstream_limit = 0, downstream_limit = 0;
long mass_raw = 0;
bool pressure_valid = false, mass_seen = false;
uint32_t mass_sample_ms = 0, last_message_ms = 0, last_poll_ms = 0, valve_changed_ms = 0;
char command[64];
size_t command_size = 0;
bool discarded = false;

void stop() {
  digitalWrite(PUMP, LOW);
  pump_on = false;
  for (uint8_t valve : VALVES) digitalWrite(valve, LOW);
  mask = 0;
  armed = false;
}

void trip(const char* name) {
  stop();
  Serial.printf("FAULT %s\n", name);
}

bool adc_write(uint8_t reg, uint16_t value) {
  Wire.beginTransmission(ADC);
  Wire.write(reg);
  Wire.write(static_cast<uint8_t>(value >> 8));
  Wire.write(static_cast<uint8_t>(value));
  return Wire.endTransmission() == 0;
}

bool adc_read(uint8_t reg, uint16_t& value) {
  Wire.beginTransmission(ADC);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(ADC, static_cast<uint8_t>(2)) != 2) return false;
  value = (static_cast<uint16_t>(Wire.read()) << 8) | static_cast<uint16_t>(Wire.read());
  return true;
}

bool pressure(uint8_t channel, int& result) {
  // ADS1115 single-ended, ±4.096 V, single shot, 250 samples/s.
  const uint16_t config = 0xC3A3 | (static_cast<uint16_t>(channel) << 12);
  if (!adc_write(1, config)) return false;
  delay(6);
  uint16_t status = 0, value = 0;
  if (!adc_read(1, status) || !(status & 0x8000) || !adc_read(0, value)) return false;
  result = static_cast<int16_t>(value);
  return result >= 900 && result <= 19500;
}

bool fresh_mass(uint32_t now) {
  return mass_seen && now - mass_sample_ms <= MAX_MASS_AGE_MS;
}

void poll_sensors(uint32_t now) {
  if (now - last_poll_ms < SENSOR_PERIOD_MS) return;
  last_poll_ms = now;
  bool up_ok = pressure(0, upstream);
  bool down_ok = pressure(1, downstream);
  pressure_valid = up_ok && down_ok;
  if (scale.is_ready()) {
    mass_raw = scale.read();
    mass_seen = mass_raw > -8388500 && mass_raw < 8388500;
    mass_sample_ms = now;
  }
  if (!armed) return;
  if (!pressure_valid || !fresh_mass(now)) {
    trip("sensor");
  } else if (upstream >= upstream_limit || downstream >= downstream_limit) {
    trip("pressure");
  }
}

void handle(char* value) {
  uint32_t now = millis();
  if (!strcmp(value, "STOP")) {
    stop();
    Serial.println("OK STOP");
  } else if (!strcmp(value, "HELLO")) {
    Serial.println("OK ROWPROBE 1");
  } else if (!strcmp(value, "READ")) {
    if (!pressure_valid || !fresh_mass(now)) {
      Serial.println("ERR sensor");
      return;
    }
    if (armed) last_message_ms = now;
    Serial.printf("S,%lu,%d,%d,%d,%ld\n",
                  static_cast<unsigned long>(now), mask, upstream, downstream, mass_raw);
  } else if (!strncmp(value, "ARM ", 4)) {
    int up = 0, down = 0;
    char extra = '\0';
    if (armed || sscanf(value + 4, "%d %d %c", &up, &down, &extra) != 2
        || up < 4500 || up > 14500 || down < 4500 || down > 14500
        || !pressure_valid || !fresh_mass(now) || upstream >= up || downstream >= down) {
      Serial.println("ERR arm");
      return;
    }
    upstream_limit = up;
    downstream_limit = down;
    last_message_ms = now;
    armed = true;
    Serial.println("OK ARM");
  } else if (!strncmp(value, "SET ", 4)) {
    int selected = 0;
    char extra = '\0';
    if (!armed || sscanf(value + 4, "%d %c", &selected, &extra) != 1 || selected < 1 || selected > 15) {
      Serial.println("ERR set");
      return;
    }
    last_message_ms = now;
    if (selected != mask) {
      digitalWrite(PUMP, LOW);
      pump_on = false;
      for (size_t row = 0; row < 4; ++row) digitalWrite(VALVES[row], selected & (1 << row) ? HIGH : LOW);
      mask = selected;
      valve_changed_ms = now;
    }
    Serial.printf("OK SET %d\n", mask);
  } else {
    Serial.println("ERR command");
  }
}
}  // namespace

void setup() {
  for (uint8_t valve : VALVES) {
    pinMode(valve, OUTPUT);
    digitalWrite(valve, LOW);
  }
  pinMode(PUMP, OUTPUT);
  stop();
  Serial.begin(115200);
  Wire.begin(21, 22, 100000);
  Wire.setTimeOut(25);
  scale.begin(HX_DATA, HX_CLOCK);
}

void loop() {
  uint32_t now = millis();
  if (armed && now - last_message_ms > WATCHDOG_MS) trip("watchdog");
  poll_sensors(now);
  // Cap work per loop so a flooded serial link cannot starve safety checks.
  for (size_t processed = 0; processed < 48 && Serial.available(); ++processed) {
    const char next = static_cast<char>(Serial.read());
    if (next == '\r') continue;
    if (next == '\n') {
      if (!discarded && command_size > 0) {
        command[command_size] = '\0';
        handle(command);
      } else if (discarded) {
        Serial.println("ERR overflow");
      }
      command_size = 0;
      discarded = false;
    } else if (command_size + 1 < sizeof(command)) {
      command[command_size++] = next;
    } else {
      discarded = true;
    }
  }
  if (armed && mask && !pump_on && millis() - valve_changed_ms >= VALVE_SETTLE_MS) {
    digitalWrite(PUMP, HIGH);
    pump_on = true;
  }
}
