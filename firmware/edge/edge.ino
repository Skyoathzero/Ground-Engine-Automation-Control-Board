#include <Arduino.h>
#include <Preferences.h>
#include <WiFi.h>
#include <esp_mac.h>
#include <esp_now.h>
#include <esp_wifi.h>

#include "engine_safety.h"
#include "link_edge.h"
#include "link_frame.h"
#include "pulse_meter.h"
#include "stand_sensors.h"
#include "thermocouple.h"

namespace pins {
constexpr uint8_t kKnob = 1;
constexpr uint8_t kCdiVolts = 2;
constexpr uint8_t kServoVolts = 3;
constexpr uint8_t kRpmPlug = 4;
constexpr uint8_t kRpmSensor = 5;
constexpr uint8_t kTestPulse = 6;
constexpr uint8_t kStarterRelay = 7;
constexpr uint8_t kPulseLed = 8;
constexpr uint8_t kStopButton = 9;
constexpr uint8_t kIgnitionRelay = 10;
constexpr uint8_t kTempCs = 11;
constexpr uint8_t kTempSck = 12;
constexpr uint8_t kTempSo = 13;
constexpr uint8_t kWindPulse = 14;
constexpr uint8_t kFlowPulse = 15;
constexpr uint8_t kScaleData = 16;
constexpr uint8_t kScaleClock = 17;
constexpr uint8_t kServo = 18;
}

namespace timing {
constexpr uint32_t kTelemetryEveryMs = 100;
constexpr uint32_t kFreshMs = 500;
constexpr uint32_t kButtonDebounceMs = 20;
constexpr uint32_t kKnobEveryMs = 20;
constexpr uint32_t kLedOnMs = 30;
constexpr uint32_t kRpmLogEveryMs = 500;
constexpr uint32_t kServoFrequencyHz = 50;
constexpr uint8_t kServoResolutionBits = 14;
constexpr uint32_t kServoPeriodUs = 20000;
constexpr uint8_t kRadioChannel = 1;
constexpr uint16_t kKnobDeadbandUs = 8;
constexpr uint32_t kConsoleBaud = 115200;
constexpr uint32_t kWatchdogNoteMs = 5000;
constexpr uint32_t kTempHalfClockUs = 2;
constexpr uint32_t kVoltsEveryMs = 100;
constexpr uint8_t kVoltsReadsPerSample = 8;
constexpr uint32_t kWindMinGapUs = 500;
constexpr uint32_t kWindWindowMs = 1000;
constexpr uint32_t kFlowMinGapUs = 500;
constexpr uint32_t kFlowWindowMs = 5000;
constexpr uint32_t kScalePollEveryMs = 20;
constexpr uint32_t kScaleHalfClockUs = 1;
}

enum class Feature : uint8_t {
  Ignition,
  Starter,
  Servo,
  Rpm,
  Button,
  Knob,
  Led,
  Link,
  Temp,
  Volts,
  Wind,
  Fuel,
  Flow,
  Count
};

constexpr size_t kFeatureCount = static_cast<size_t>(Feature::Count);
const char* const kFeatureNames[kFeatureCount] = {"ign",    "starter", "servo", "rpm",
                                                  "button", "knob",    "led",   "link",
                                                  "temp",   "volts",   "wind",  "fuel",
                                                  "flow"};

enum class LogTag : uint8_t { Safety, Link, Rpm, Knob, Count };

constexpr size_t kLogTagCount = static_cast<size_t>(LogTag::Count);
const char* const kLogTagNames[kLogTagCount] = {"safety", "link", "rpm", "knob"};

struct RadioItem {
  uint8_t mac[6];
  uint8_t length;
  uint8_t bytes[peerlink::kMaxFrameSize];
};

struct PulseChannel {
  pulse::Snapshot snapshot;
  portMUX_TYPE guard = portMUX_INITIALIZER_UNLOCKED;
};

struct WindCounter {
  bool seen_edge = false;
  uint32_t last_edge_us = 0;
  uint32_t window_pulses = 0;
  uint32_t total_pulses = 0;
  portMUX_TYPE guard = portMUX_INITIALIZER_UNLOCKED;
};

struct FlowCounter {
  bool seen_edge = false;
  uint32_t last_edge_us = 0;
  uint32_t window_pulses = 0;
  uint32_t total_pulses = 0;
  portMUX_TYPE guard = portMUX_INITIALIZER_UNLOCKED;
};

struct FuelSampler {
  static constexpr size_t kWindowSize = 8;
  bool polled = false;
  uint32_t polled_ms = 0;
  int32_t counts[kWindowSize] = {};
  size_t count_used = 0;
  size_t count_next = 0;
  int64_t count_sum = 0;
  fuel_scale::Sample sample;
};

Preferences settings_store;
engine::State safety_state;
engine::Limits limits;
engine::Decision last_decision;
peerlink::EdgeLink edge_link;
pulse::Settings pulse_settings;
PulseChannel plug_channel;
PulseChannel sensor_channel;
thermocouple::Settings temp_settings;
thermocouple::Sample temp_sample;
bool volts_sampled = false;
uint32_t volts_sampled_ms = 0;
uint32_t cdi_pin_mv = 0;
uint32_t servo_pin_mv = 0;
WindCounter wind_counter;
uint32_t wind_window_ms = 0;
uint16_t wind_tenth_mm_per_pulse = wind_speed::kCupSensorTenthMmPerPulse;
wind_speed::Reading wind_reading = wind_speed::kWindOff;
FlowCounter flow_counter;
uint32_t flow_window_ms = 0;
uint32_t flow_last_window_pulses = 0;
uint32_t flow_last_elapsed_ms = 0;
uint32_t flow_pulses_per_litre = 0;
FuelSampler fuel_sampler;
fuel_scale::Calibration fuel_calibration;
uint16_t fuel_full_grams = 0;
portMUX_TYPE hx711_guard = portMUX_INITIALIZER_UNLOCKED;
QueueHandle_t radio_queue = nullptr;
hw_timer_t* test_pulse_timer = nullptr;

bool feature_enabled[kFeatureCount] = {};
bool log_enabled[kLogTagCount] = {true, false, false, false};
bool relay_active_level = LOW;
bool rpm_from_sensor = false;

namespace starter_setting {
constexpr uint16_t kCrankSecondsDefault = 30;
constexpr uint16_t kCrankSecondsLowest = 1;
constexpr uint16_t kCrankSecondsHighest = 120;
constexpr uint16_t kRestSecondsDefault = 0;
constexpr uint16_t kRestSecondsHighest = 60;
constexpr uint8_t kTriesUnlimited = 0;
constexpr uint8_t kTriesHighest = 50;
constexpr uint8_t kAttemptsNeverReached = 255;
constexpr uint32_t kMsPerSecond = 1000;
}

uint8_t starter_tries = starter_setting::kTriesUnlimited;
bool rpm_guard = false;
bool peer_known = false;
uint8_t peer_mac[6] = {};
bool radio_started = false;
bool heartbeat_pending = false;
bool test_pulse_level = false;
uint32_t test_pulse_hz = 0;
volatile uint32_t pulse_led_count = 0;
uint32_t pulse_led_seen = 0;
uint32_t pulse_led_off_at_ms = 0;
bool button_pressed = false;
bool button_raw_last = false;
uint32_t button_changed_ms = 0;
bool relay_check_passed = false;
bool relay_check_running = false;
uint16_t knob_width_us = 0;
uint32_t knob_sampled_ms = 0;
uint32_t telemetry_sent_ms = 0;
uint32_t rpm_logged_ms = 0;
uint32_t frames_received = 0;
uint32_t frames_ignored = 0;
uint32_t frames_bad = 0;
volatile uint32_t frames_delivered = 0;
volatile uint32_t frames_unanswered = 0;
uint32_t telemetry_failed = 0;
uint16_t servo_written_us = 0;
char console_line[96];
size_t console_length = 0;

bool enabled(Feature feature) { return feature_enabled[static_cast<size_t>(feature)]; }

bool logging(LogTag tag) { return log_enabled[static_cast<size_t>(tag)]; }

void IRAM_ATTR on_plug_edge() {
  const uint32_t now_us = micros();
  portENTER_CRITICAL_ISR(&plug_channel.guard);
  const bool accepted = pulse::accept_edge(plug_channel.snapshot, now_us, pulse_settings);
  portEXIT_CRITICAL_ISR(&plug_channel.guard);
  if (accepted && !rpm_from_sensor) pulse_led_count = pulse_led_count + 1;
}

void IRAM_ATTR on_sensor_edge() {
  const uint32_t now_us = micros();
  portENTER_CRITICAL_ISR(&sensor_channel.guard);
  const bool accepted = pulse::accept_edge(sensor_channel.snapshot, now_us, pulse_settings);
  portEXIT_CRITICAL_ISR(&sensor_channel.guard);
  if (accepted && rpm_from_sensor) pulse_led_count = pulse_led_count + 1;
}

void IRAM_ATTR on_test_pulse_tick() {
  test_pulse_level = !test_pulse_level;
  digitalWrite(pins::kTestPulse, test_pulse_level ? HIGH : LOW);
}

void IRAM_ATTR on_wind_edge() {
  const uint32_t now_us = micros();
  portENTER_CRITICAL_ISR(&wind_counter.guard);
  if (!wind_counter.seen_edge || (now_us - wind_counter.last_edge_us) >= timing::kWindMinGapUs) {
    wind_counter.seen_edge = true;
    wind_counter.last_edge_us = now_us;
    wind_counter.window_pulses = wind_counter.window_pulses + 1;
    wind_counter.total_pulses = wind_counter.total_pulses + 1;
  }
  portEXIT_CRITICAL_ISR(&wind_counter.guard);
}

void clear_wind_counter() {
  portENTER_CRITICAL(&wind_counter.guard);
  wind_counter.seen_edge = false;
  wind_counter.last_edge_us = 0;
  wind_counter.window_pulses = 0;
  wind_counter.total_pulses = 0;
  portEXIT_CRITICAL(&wind_counter.guard);
}

uint32_t wind_total_pulses() {
  portENTER_CRITICAL(&wind_counter.guard);
  const uint32_t total = wind_counter.total_pulses;
  portEXIT_CRITICAL(&wind_counter.guard);
  return total;
}

void IRAM_ATTR on_flow_edge() {
  const uint32_t now_us = micros();
  portENTER_CRITICAL_ISR(&flow_counter.guard);
  if (!flow_counter.seen_edge || (now_us - flow_counter.last_edge_us) >= timing::kFlowMinGapUs) {
    flow_counter.seen_edge = true;
    flow_counter.last_edge_us = now_us;
    flow_counter.window_pulses = flow_counter.window_pulses + 1;
    flow_counter.total_pulses = flow_counter.total_pulses + 1;
  }
  portEXIT_CRITICAL_ISR(&flow_counter.guard);
}

void clear_flow_counter() {
  portENTER_CRITICAL(&flow_counter.guard);
  flow_counter.seen_edge = false;
  flow_counter.last_edge_us = 0;
  flow_counter.window_pulses = 0;
  flow_counter.total_pulses = 0;
  portEXIT_CRITICAL(&flow_counter.guard);
}

uint32_t flow_total_pulses() {
  portENTER_CRITICAL(&flow_counter.guard);
  const uint32_t total = flow_counter.total_pulses;
  portEXIT_CRITICAL(&flow_counter.guard);
  return total;
}

fuel_flow::Reading current_flow_reading() {
  return fuel_flow::interpret(enabled(Feature::Flow), flow_last_window_pulses,
                              flow_last_elapsed_ms, flow_total_pulses(), flow_pulses_per_litre);
}

supply_voltage::Reading cdi_reading() {
  return supply_voltage::interpret(enabled(Feature::Volts), cdi_pin_mv);
}

supply_voltage::Reading servo_reading() {
  return supply_voltage::interpret(enabled(Feature::Volts), servo_pin_mv);
}

wind_speed::Reading current_wind_reading() {
  return enabled(Feature::Wind) ? wind_reading : wind_speed::kWindOff;
}

fuel_scale::Reading current_fuel_reading(uint32_t now_ms) {
  return fuel_scale::interpret(enabled(Feature::Fuel), fuel_sampler.sample, now_ms,
                               fuel_calibration);
}

bool fuel_sample_fresh(uint32_t now_ms) {
  return enabled(Feature::Fuel) && fuel_sampler.sample.taken &&
         (now_ms - fuel_sampler.sample.taken_ms) <= fuel_scale::kSilentAfterMs &&
         !fuel_scale::railed(fuel_sampler.sample.raw);
}

pulse::Snapshot snapshot_of(PulseChannel& channel) {
  portENTER_CRITICAL(&channel.guard);
  const pulse::Snapshot copy = channel.snapshot;
  portEXIT_CRITICAL(&channel.guard);
  return copy;
}

void clear_channel(PulseChannel& channel) {
  portENTER_CRITICAL(&channel.guard);
  channel.snapshot = pulse::Snapshot{};
  portEXIT_CRITICAL(&channel.guard);
}

uint32_t rpm_of(PulseChannel& channel) {
  return pulse::rpm(snapshot_of(channel), micros(), pulse_settings);
}

uint32_t measured_rpm() {
  if (!enabled(Feature::Rpm)) return 0;
  return rpm_of(rpm_from_sensor ? sensor_channel : plug_channel);
}

void on_radio_sent(const esp_now_send_info_t*, esp_now_send_status_t status) {
  if (status == ESP_NOW_SEND_SUCCESS) {
    frames_delivered = frames_delivered + 1;
  } else {
    frames_unanswered = frames_unanswered + 1;
  }
}

uint8_t radio_channel() {
  uint8_t primary = 0;
  wifi_second_chan_t secondary = WIFI_SECOND_CHAN_NONE;
  if (esp_wifi_get_channel(&primary, &secondary) != ESP_OK) return 0;
  return primary;
}

void on_radio_frame(const esp_now_recv_info_t* info, const uint8_t* data, int length) {
  if (radio_queue == nullptr || length <= 0 || length > static_cast<int>(peerlink::kMaxFrameSize)) {
    return;
  }
  RadioItem item;
  memcpy(item.mac, info->src_addr, sizeof(item.mac));
  item.length = static_cast<uint8_t>(length);
  memcpy(item.bytes, data, item.length);
  xQueueSend(radio_queue, &item, 0);
}

void release_pin(uint8_t pin) { pinMode(pin, INPUT); }

void drive_relay(uint8_t pin, bool energized) {
  digitalWrite(pin, energized ? relay_active_level : !relay_active_level);
}

void claim_relay(uint8_t pin) {
  digitalWrite(pin, !relay_active_level);
  pinMode(pin, OUTPUT);
  digitalWrite(pin, !relay_active_level);
}

void write_servo(uint16_t width_us) {
  const uint32_t full_scale = 1u << timing::kServoResolutionBits;
  const uint32_t duty = (static_cast<uint32_t>(width_us) * full_scale) / timing::kServoPeriodUs;
  ledcWrite(pins::kServo, duty);
  servo_written_us = width_us;
}

void apply_outputs(const engine::Decision& decision) {
  if (enabled(Feature::Ignition)) drive_relay(pins::kIgnitionRelay, decision.ignition_on);
  if (enabled(Feature::Starter)) drive_relay(pins::kStarterRelay, decision.starter_on);
  if (enabled(Feature::Servo) && decision.throttle_us != servo_written_us) {
    write_servo(decision.throttle_us);
  }
}

void log_events(const engine::Decision& decision) {
  if (!logging(LogTag::Safety) || decision.events == engine::EventNone) return;
  const uint16_t events = decision.events;
  if (events & engine::EventCrankBegan) Serial.println("[safety] crank began");
  if (events & engine::EventJogBegan) Serial.println("[safety] starter test began");
  if (events & engine::EventStarterTimedOut) Serial.println("[safety] starter timed out");
  if (events & engine::EventEngineCaught) Serial.println("[safety] engine caught, starter released");
  if (events & engine::EventCrankFailed) {
    Serial.printf("[safety] crank failed, tries used %u of %u\n", safety_state.attempts,
                  limits.max_attempts);
  }
  if (events & engine::EventLocked) Serial.println("[safety] locked: no more tries until reset");
  if (events & engine::EventKilledHardOverspeed) {
    Serial.println("[safety] ignition cut: hard overspeed");
  }
  if (events & engine::EventKilledLostSignal) {
    Serial.println("[safety] ignition cut: pulse signal lost while running");
  }
  if (events & engine::EventKilledLinkLost) Serial.println("[safety] ignition cut: link lost");
  if (events & engine::EventThrottleIdledLinkLost) {
    Serial.println("[safety] throttle to idle: link lost");
  }
  if (events & engine::EventTrippedButton) Serial.println("[safety] throttle to idle: stop button");
  if (events & engine::EventTrippedOverspeed) Serial.println("[safety] throttle to idle: overspeed");
  if (events & engine::EventIgnitionChanged) {
    Serial.printf("[safety] ignition %s\n", safety_state.ignition ? "on" : "off");
  }
  if (events & engine::EventStarterChanged) {
    Serial.printf("[safety] starter %s\n", engine::starter_text(safety_state.starter));
  }
  if (events & engine::EventThrottleChanged) {
    Serial.printf("[safety] throttle %u us\n", decision.throttle_us);
  }
  if (events & engine::EventLatchChanged) {
    Serial.printf("[safety] throttle latch %s\n", safety_state.latch ? "set" : "cleared");
  }
}

void apply_starter_tries() {
  limits.max_attempts = starter_tries == starter_setting::kTriesUnlimited
                            ? starter_setting::kAttemptsNeverReached
                            : starter_tries;
}

engine::Verdict set_crank_seconds(uint16_t seconds) {
  if (seconds < starter_setting::kCrankSecondsLowest ||
      seconds > starter_setting::kCrankSecondsHighest) {
    return engine::Verdict::RefusedUnknown;
  }
  limits.crank_limit_ms = seconds * starter_setting::kMsPerSecond;
  settings_store.putUShort("crank_s", seconds);
  return engine::Verdict::Accepted;
}

engine::Verdict set_rest_seconds(uint16_t seconds) {
  if (seconds > starter_setting::kRestSecondsHighest) return engine::Verdict::RefusedUnknown;
  limits.rest_ms = seconds * starter_setting::kMsPerSecond;
  settings_store.putUShort("rest_s", seconds);
  return engine::Verdict::Accepted;
}

engine::Verdict set_starter_tries(uint16_t tries) {
  if (tries > starter_setting::kTriesHighest) return engine::Verdict::RefusedUnknown;
  starter_tries = static_cast<uint8_t>(tries);
  apply_starter_tries();
  settings_store.putUChar("tries", starter_tries);
  return engine::Verdict::Accepted;
}

engine::Verdict set_rpm_guard(bool on) {
  rpm_guard = on;
  settings_store.putBool("rpm_guard", rpm_guard);
  return engine::Verdict::Accepted;
}

engine::Verdict set_wind_factor(uint32_t factor, bool verbose) {
  if (factor == 0 || factor > UINT16_MAX) {
    if (verbose) Serial.println("usage: wind factor <1..65535>");
    return engine::Verdict::RefusedUnknown;
  }
  wind_tenth_mm_per_pulse = static_cast<uint16_t>(factor);
  settings_store.putUShort("wind_factor", wind_tenth_mm_per_pulse);
  if (verbose) Serial.printf("wind factor: saved %u\n", wind_tenth_mm_per_pulse);
  return engine::Verdict::Accepted;
}

engine::Verdict set_fuel_empty(bool verbose) {
  if (!enabled(Feature::Fuel)) {
    if (verbose) Serial.println("fuel empty: enable fuel first");
    return engine::Verdict::RefusedFeatureOff;
  }
  if (!fuel_sample_fresh(millis())) {
    if (verbose) Serial.println("fuel empty: no fresh reading from the scale");
    return engine::Verdict::RefusedUnknown;
  }
  fuel_calibration.empty_count = fuel_scale::signed_count(fuel_sampler.sample.raw);
  settings_store.putInt("fuel_empty", fuel_calibration.empty_count);
  if (verbose) {
    Serial.printf("fuel empty: saved empty=%ld\n",
                  static_cast<long>(fuel_calibration.empty_count));
  }
  return engine::Verdict::Accepted;
}

engine::Verdict set_fuel_weight(uint32_t grams, bool verbose) {
  if (grams == 0 || grams > UINT16_MAX) {
    if (verbose) Serial.println("fuel weight: grams must be 1..65535");
    return engine::Verdict::RefusedUnknown;
  }
  if (!enabled(Feature::Fuel)) {
    if (verbose) Serial.println("fuel weight: enable fuel first");
    return engine::Verdict::RefusedFeatureOff;
  }
  if (!fuel_sample_fresh(millis())) {
    if (verbose) Serial.println("fuel weight: no fresh reading from the scale");
    return engine::Verdict::RefusedUnknown;
  }
  const int32_t current = fuel_scale::signed_count(fuel_sampler.sample.raw);
  const int32_t per_kg =
      fuel_scale::counts_per_kilogram(fuel_calibration.empty_count, current, grams);
  if (per_kg == 0) {
    if (verbose) Serial.println("fuel weight: scale count did not move from empty");
    return engine::Verdict::RefusedUnknown;
  }
  fuel_calibration.counts_per_kilogram = per_kg;
  settings_store.putInt("fuel_per_kg", fuel_calibration.counts_per_kilogram);
  if (verbose) {
    Serial.printf("fuel weight: saved per_kg=%ld\n",
                  static_cast<long>(fuel_calibration.counts_per_kilogram));
  }
  return engine::Verdict::Accepted;
}

engine::Verdict set_fuel_full(bool verbose) {
  if (!enabled(Feature::Fuel)) {
    if (verbose) Serial.println("fuel full: enable fuel first");
    return engine::Verdict::RefusedFeatureOff;
  }
  const fuel_scale::Reading reading = current_fuel_reading(millis());
  if (reading.state != fuel_scale::State::Ok || reading.grams == 0) {
    if (verbose) Serial.println("fuel full: scale must read above 0 g");
    return engine::Verdict::RefusedUnknown;
  }
  fuel_full_grams = reading.grams;
  settings_store.putUShort("fuel_full_g", fuel_full_grams);
  if (verbose) Serial.printf("fuel full: saved full_g=%u\n", fuel_full_grams);
  return engine::Verdict::Accepted;
}

bool store_flow_factor(uint32_t per_litre) {
  if (settings_store.putUInt("flow_ppl", per_litre) != sizeof(per_litre)) {
    Serial.println("flow: calibration write failed; factor unchanged");
    return false;
  }
  flow_pulses_per_litre = per_litre;
  return true;
}

engine::Verdict set_flow_factor(uint32_t pulses_per_litre, bool verbose) {
  if (pulses_per_litre == 0 || pulses_per_litre > fuel_flow::kHighestPulsesPerLitre) {
    if (verbose) Serial.println("usage: flow factor <1..10000000>");
    return engine::Verdict::RefusedUnknown;
  }
  if (!store_flow_factor(pulses_per_litre)) return engine::Verdict::RefusedUnknown;
  if (verbose) {
    Serial.printf("flow factor: saved %lu\n",
                  static_cast<unsigned long>(flow_pulses_per_litre));
  }
  return engine::Verdict::Accepted;
}

engine::Verdict zero_flow_used(bool verbose) {
  portENTER_CRITICAL(&flow_counter.guard);
  flow_counter.total_pulses = 0;
  portEXIT_CRITICAL(&flow_counter.guard);
  if (verbose) Serial.println("flow zero: used count cleared");
  return engine::Verdict::Accepted;
}

engine::Verdict measure_flow(uint32_t millilitres, bool save, bool verbose) {
  if (millilitres == 0 || millilitres > UINT16_MAX) {
    if (verbose) Serial.println("flow: millilitres must be 1..65535");
    return engine::Verdict::RefusedUnknown;
  }
  if (!enabled(Feature::Flow)) {
    if (verbose) Serial.println("flow: enable flow first");
    return engine::Verdict::RefusedFeatureOff;
  }
  const uint32_t pulses = flow_total_pulses();
  const uint32_t per_litre = fuel_flow::pulses_per_litre_from(pulses, millilitres);
  if (per_litre == 0) {
    if (verbose) Serial.println("flow: no pulses counted or result out of range; nothing saved");
    return engine::Verdict::RefusedUnknown;
  }
  if (!save) {
    Serial.printf("flow check: pulses=%lu measured_ml=%lu candidate_per_litre=%lu "
                  "current_per_litre=%lu (not saved)\n",
                  static_cast<unsigned long>(pulses), static_cast<unsigned long>(millilitres),
                  static_cast<unsigned long>(per_litre), static_cast<unsigned long>(flow_pulses_per_litre));
    return engine::Verdict::Accepted;
  }
  if (!store_flow_factor(per_litre)) return engine::Verdict::RefusedUnknown;
  if (verbose) {
    Serial.printf("flow measured: saved per_litre=%lu\n",
                  static_cast<unsigned long>(flow_pulses_per_litre));
  }
  return engine::Verdict::Accepted;
}

engine::Decision run_safety(const engine::Command& command) {
  if (starter_tries == starter_setting::kTriesUnlimited) {
    safety_state.attempts = 0;
    safety_state.locked = false;
  }
  engine::Input input;
  input.now_ms = millis();
  input.rpm = rpm_guard ? measured_rpm() : 0;
  input.heartbeat = heartbeat_pending;
  input.button_pressed = enabled(Feature::Button) && button_pressed;
  input.command = command;
  heartbeat_pending = false;
  const engine::Decision decision = engine::step(safety_state, limits, input);
  apply_outputs(decision);
  log_events(decision);
  last_decision = decision;
  return decision;
}

bool feature_allows(const engine::Command& command) {
  switch (command.kind) {
    case engine::CommandKind::IgnitionOn: return enabled(Feature::Ignition);
    case engine::CommandKind::Start:
    case engine::CommandKind::JogOn: return enabled(Feature::Starter);
    case engine::CommandKind::ThrottleSet:
      return enabled(Feature::Servo) || command.throttle_us <= limits.throttle_idle_us;
    default: return true;
  }
}

engine::Verdict submit(const engine::Command& command) {
  if (!feature_allows(command)) return engine::Verdict::RefusedFeatureOff;
  return run_safety(command).verdict;
}

engine::Verdict submit_local(engine::CommandKind kind, uint16_t throttle_us = 0) {
  engine::Command command;
  command.kind = kind;
  command.source = engine::Source::Local;
  command.throttle_us = throttle_us;
  return submit(command);
}

void stop_test_pulse() {
  if (test_pulse_timer != nullptr) {
    timerEnd(test_pulse_timer);
    test_pulse_timer = nullptr;
  }
  release_pin(pins::kTestPulse);
  test_pulse_hz = 0;
}

void start_test_pulse(uint32_t hz) {
  stop_test_pulse();
  if (hz == 0) return;
  test_pulse_level = false;
  digitalWrite(pins::kTestPulse, LOW);
  pinMode(pins::kTestPulse, OUTPUT);
  test_pulse_timer = timerBegin(1000000);
  if (test_pulse_timer == nullptr) {
    Serial.println("[pulse] could not start the timer");
    release_pin(pins::kTestPulse);
    return;
  }
  timerAttachInterrupt(test_pulse_timer, &on_test_pulse_tick);
  timerAlarm(test_pulse_timer, 500000u / hz, true, 0);
  test_pulse_hz = hz;
}

bool start_radio() {
  if (radio_started) return true;
  if (radio_queue == nullptr) radio_queue = xQueueCreate(16, sizeof(RadioItem));
  if (radio_queue == nullptr) return false;
  WiFi.mode(WIFI_STA);
  esp_wifi_set_channel(timing::kRadioChannel, WIFI_SECOND_CHAN_NONE);
  if (esp_now_init() != ESP_OK) return false;
  esp_now_register_recv_cb(on_radio_frame);
  esp_now_register_send_cb(on_radio_sent);
  radio_started = true;
  return true;
}

void forget_radio_peer() {
  if (radio_started && peer_known && esp_now_is_peer_exist(peer_mac)) esp_now_del_peer(peer_mac);
}

bool register_radio_peer() {
  if (!radio_started || !peer_known) return false;
  if (esp_now_is_peer_exist(peer_mac)) return true;
  esp_now_peer_info_t peer = {};
  memcpy(peer.peer_addr, peer_mac, sizeof(peer_mac));
  peer.channel = 0;
  peer.ifidx = WIFI_IF_STA;
  peer.encrypt = false;
  return esp_now_add_peer(&peer) == ESP_OK;
}

void stop_radio() {
  if (!radio_started) return;
  esp_now_unregister_recv_cb();
  esp_now_unregister_send_cb();
  esp_now_deinit();
  WiFi.mode(WIFI_OFF);
  radio_started = false;
}

bool enable_feature(Feature feature) {
  switch (feature) {
    case Feature::Ignition: claim_relay(pins::kIgnitionRelay); break;
    case Feature::Starter: claim_relay(pins::kStarterRelay); break;
    case Feature::Servo:
      if (!ledcAttach(pins::kServo, timing::kServoFrequencyHz, timing::kServoResolutionBits)) {
        return false;
      }
      write_servo(limits.throttle_idle_us);
      break;
    case Feature::Rpm:
      clear_channel(plug_channel);
      clear_channel(sensor_channel);
      pinMode(pins::kRpmPlug, INPUT);
      pinMode(pins::kRpmSensor, INPUT_PULLUP);
      attachInterrupt(digitalPinToInterrupt(pins::kRpmPlug), on_plug_edge, FALLING);
      attachInterrupt(digitalPinToInterrupt(pins::kRpmSensor), on_sensor_edge, FALLING);
      break;
    case Feature::Button:
      pinMode(pins::kStopButton, INPUT_PULLUP);
      button_pressed = false;
      button_raw_last = false;
      break;
    case Feature::Knob: analogReadResolution(12); break;
    case Feature::Led:
      digitalWrite(pins::kPulseLed, LOW);
      pinMode(pins::kPulseLed, OUTPUT);
      break;
    case Feature::Link:
      if (!start_radio()) return false;
      register_radio_peer();
      break;
    case Feature::Temp:
      temp_sample = thermocouple::Sample{};
      digitalWrite(pins::kTempCs, HIGH);
      pinMode(pins::kTempCs, OUTPUT);
      digitalWrite(pins::kTempSck, LOW);
      pinMode(pins::kTempSck, OUTPUT);
      pinMode(pins::kTempSo, INPUT_PULLUP);
      break;
    case Feature::Volts:
      analogSetPinAttenuation(pins::kCdiVolts, ADC_11db);
      analogSetPinAttenuation(pins::kServoVolts, ADC_11db);
      volts_sampled = false;
      cdi_pin_mv = 0;
      servo_pin_mv = 0;
      break;
    case Feature::Wind:
      clear_wind_counter();
      wind_window_ms = millis();
      wind_reading = wind_speed::kWindStill;
      pinMode(pins::kWindPulse, INPUT_PULLUP);
      attachInterrupt(digitalPinToInterrupt(pins::kWindPulse), on_wind_edge, FALLING);
      break;
    case Feature::Fuel:
      fuel_sampler = FuelSampler{};
      pinMode(pins::kScaleData, INPUT_PULLUP);
      digitalWrite(pins::kScaleClock, LOW);
      pinMode(pins::kScaleClock, OUTPUT);
      digitalWrite(pins::kScaleClock, LOW);
      break;
    case Feature::Flow:
      clear_flow_counter();
      flow_window_ms = millis();
      flow_last_window_pulses = 0;
      flow_last_elapsed_ms = 0;
      pinMode(pins::kFlowPulse, INPUT_PULLUP);
      attachInterrupt(digitalPinToInterrupt(pins::kFlowPulse), on_flow_edge, FALLING);
      break;
    case Feature::Count: return false;
  }
  feature_enabled[static_cast<size_t>(feature)] = true;
  return true;
}

void disable_feature(Feature feature) {
  if (feature == Feature::Ignition || feature == Feature::Starter) relay_check_running = false;
  switch (feature) {
    case Feature::Ignition:
      submit_local(engine::CommandKind::IgnitionOff);
      release_pin(pins::kIgnitionRelay);
      break;
    case Feature::Starter:
      submit_local(engine::CommandKind::Stop);
      release_pin(pins::kStarterRelay);
      break;
    case Feature::Servo:
      submit_local(engine::CommandKind::ThrottleIdle);
      ledcDetach(pins::kServo);
      release_pin(pins::kServo);
      servo_written_us = 0;
      break;
    case Feature::Rpm:
      detachInterrupt(digitalPinToInterrupt(pins::kRpmPlug));
      detachInterrupt(digitalPinToInterrupt(pins::kRpmSensor));
      break;
    case Feature::Button: release_pin(pins::kStopButton); break;
    case Feature::Knob: break;
    case Feature::Led: release_pin(pins::kPulseLed); break;
    case Feature::Link: stop_radio(); break;
    case Feature::Temp:
      release_pin(pins::kTempCs);
      release_pin(pins::kTempSck);
      release_pin(pins::kTempSo);
      temp_sample = thermocouple::Sample{};
      break;
    case Feature::Volts:
      release_pin(pins::kCdiVolts);
      release_pin(pins::kServoVolts);
      volts_sampled = false;
      cdi_pin_mv = 0;
      servo_pin_mv = 0;
      break;
    case Feature::Wind:
      detachInterrupt(digitalPinToInterrupt(pins::kWindPulse));
      release_pin(pins::kWindPulse);
      clear_wind_counter();
      wind_reading = wind_speed::kWindOff;
      break;
    case Feature::Fuel:
      release_pin(pins::kScaleData);
      release_pin(pins::kScaleClock);
      fuel_sampler = FuelSampler{};
      break;
    case Feature::Flow:
      detachInterrupt(digitalPinToInterrupt(pins::kFlowPulse));
      release_pin(pins::kFlowPulse);
      clear_flow_counter();
      flow_last_window_pulses = 0;
      flow_last_elapsed_ms = 0;
      break;
    case Feature::Count: return;
  }
  feature_enabled[static_cast<size_t>(feature)] = false;
}

constexpr Feature kEngineOutputs[] = {Feature::Ignition, Feature::Starter, Feature::Servo};

void enable_engine_outputs() {
  for (Feature feature : kEngineOutputs) {
    if (!enabled(feature)) enable_feature(feature);
  }
}

engine::Verdict begin_relay_check() {
  relay_check_running = true;
  enable_engine_outputs();
  Serial.println("[relay] check started: ign, starter and servo enabled until power-off");
  return engine::Verdict::Accepted;
}

engine::Verdict confirm_relay_check() {
  if ((!relay_check_running && !relay_check_passed) ||
      !enabled(Feature::Ignition) || !enabled(Feature::Starter)) {
    return engine::Verdict::RefusedNoRelayCheck;
  }
  if (!settings_store.putBool("relay_ok", true)) {
    Serial.println("[relay] could not save approval");
    return engine::Verdict::RefusedUnknown;
  }
  relay_check_passed = true;
  relay_check_running = false;
  Serial.println("[relay] check passed: ign, starter and servo are enabled at every power-up");
  return engine::Verdict::Accepted;
}

void print_mac(const uint8_t* mac) {
  Serial.printf("%02X:%02X:%02X:%02X:%02X:%02X", mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
}

void print_own_mac() {
  uint8_t mac[6] = {};
  esp_read_mac(mac, ESP_MAC_WIFI_STA);
  print_mac(mac);
}

void print_status() {
  const uint32_t now_ms = millis();
  Serial.printf("[ign] enabled=%d on=%d owner=%s pin=%u\n", enabled(Feature::Ignition),
                safety_state.ignition, engine::owner_text(safety_state.ignition_owner),
                pins::kIgnitionRelay);
  Serial.printf("[starter] enabled=%d state=%s tries=%u/%u locked=%d rest_left_ms=%lu pin=%u "
                "crank_limit_s=%lu rest_s=%lu tries_limit=%u\n",
                enabled(Feature::Starter), engine::starter_text(safety_state.starter),
                safety_state.attempts, limits.max_attempts, safety_state.locked,
                static_cast<unsigned long>(last_decision.rest_left_ms), pins::kStarterRelay,
                static_cast<unsigned long>(limits.crank_limit_ms / starter_setting::kMsPerSecond),
                static_cast<unsigned long>(limits.rest_ms / starter_setting::kMsPerSecond),
                starter_tries);
  Serial.printf("[servo] enabled=%d width_us=%u latch=%d owner=%s limits=%u..%u pin=%u\n",
                enabled(Feature::Servo), last_decision.throttle_us, safety_state.latch,
                engine::owner_text(safety_state.throttle_owner), limits.throttle_idle_us,
                limits.throttle_max_us, pins::kServo);
  const pulse::Snapshot plug = snapshot_of(plug_channel);
  const pulse::Snapshot sensor = snapshot_of(sensor_channel);
  Serial.printf("[rpm] enabled=%d guard=%d source=%s rpm=%lu state=%s caught_at=%lu soft=%lu "
                "hard=%lu\n",
                enabled(Feature::Rpm), rpm_guard, rpm_from_sensor ? "sensor" : "plug",
                static_cast<unsigned long>(measured_rpm()), engine::band_text(last_decision.band),
                static_cast<unsigned long>(limits.caught_rpm),
                static_cast<unsigned long>(limits.soft_overspeed_rpm),
                static_cast<unsigned long>(limits.hard_overspeed_rpm));
  Serial.printf("[rpm] plug pin=%u rpm=%lu pulses=%lu rejected=%lu\n", pins::kRpmPlug,
                static_cast<unsigned long>(enabled(Feature::Rpm) ? rpm_of(plug_channel) : 0),
                static_cast<unsigned long>(plug.accepted),
                static_cast<unsigned long>(plug.rejected));
  Serial.printf("[rpm] sensor pin=%u rpm=%lu pulses=%lu rejected=%lu\n", pins::kRpmSensor,
                static_cast<unsigned long>(enabled(Feature::Rpm) ? rpm_of(sensor_channel) : 0),
                static_cast<unsigned long>(sensor.accepted),
                static_cast<unsigned long>(sensor.rejected));
  Serial.printf("[pulse] test_hz=%lu pin=%u\n", static_cast<unsigned long>(test_pulse_hz),
                pins::kTestPulse);
  Serial.printf("[button] enabled=%d pressed=%d pin=%u\n", enabled(Feature::Button),
                button_pressed, pins::kStopButton);
  Serial.printf("[knob] enabled=%d width_us=%u pin=%u\n", enabled(Feature::Knob), knob_width_us,
                pins::kKnob);
  Serial.printf("[led] enabled=%d pin=%u\n", enabled(Feature::Led), pins::kPulseLed);
  Serial.printf("[link] enabled=%d alive=%d peer=", enabled(Feature::Link),
                peerlink::alive(edge_link, now_ms, limits.link_timeout_ms));
  if (peer_known) {
    print_mac(peer_mac);
  } else {
    Serial.print("none");
  }
  Serial.print(" own=");
  print_own_mac();
  Serial.printf(" channel=%u received=%lu ignored=%lu bad=%lu sent_delivered=%lu sent_unanswered=%lu "
                "send_failed=%lu unauthenticated=1\n",
                radio_started ? radio_channel() : 0, static_cast<unsigned long>(frames_received),
                static_cast<unsigned long>(frames_ignored),
                static_cast<unsigned long>(frames_bad),
                static_cast<unsigned long>(frames_delivered),
                static_cast<unsigned long>(frames_unanswered),
                static_cast<unsigned long>(telemetry_failed));
  Serial.printf("[relay] active_level=%s check_passed=%d\n",
                relay_active_level == LOW ? "low" : "high", relay_check_passed);
  Serial.printf("[relay] check_running=%d outputs_enabled_at_power_up=%d\n", relay_check_running,
                relay_check_passed);
  const thermocouple::Reading temp_reading =
      thermocouple::interpret(temp_sample, now_ms, temp_settings);
  Serial.printf("[temp] enabled=%d state=%s c=%u.%02u raw=0x%04x pins=%u,%u,%u\n",
                enabled(Feature::Temp), thermocouple::state_text(temp_reading.state),
                temp_reading.quarter_c / 4, (temp_reading.quarter_c % 4) * 25, temp_sample.word,
                pins::kTempSck, pins::kTempCs, pins::kTempSo);
  const supply_voltage::Reading cdi = cdi_reading();
  const supply_voltage::Reading servo = servo_reading();
  Serial.printf("[volts] enabled=%d cdi=%s cdi_mv=%u servo=%s servo_mv=%u pin_mv=%lu,%lu pins=%u,%u\n",
                enabled(Feature::Volts), supply_voltage::state_text(cdi.state), cdi.millivolts,
                supply_voltage::state_text(servo.state), servo.millivolts,
                static_cast<unsigned long>(cdi_pin_mv), static_cast<unsigned long>(servo_pin_mv),
                pins::kCdiVolts, pins::kServoVolts);
  const wind_speed::Reading wind = current_wind_reading();
  Serial.printf("[wind] enabled=%d state=%s cm_s=%u pulses=%lu tenth_mm_per_pulse=%u pin=%u\n",
                enabled(Feature::Wind), wind_speed::state_text(wind.state), wind.cm_per_s,
                static_cast<unsigned long>(wind_total_pulses()), wind_tenth_mm_per_pulse,
                pins::kWindPulse);
  const fuel_scale::Reading fuel = current_fuel_reading(now_ms);
  const uint8_t fuel_pct = fuel.state == fuel_scale::State::Ok
                               ? fuel_scale::percent_of_full(fuel.grams, fuel_full_grams)
                               : fuel_scale::kNoPercent;
  const int32_t current_count =
      fuel_sampler.sample.taken ? fuel_scale::signed_count(fuel_sampler.sample.raw) : 0;
  Serial.printf("[fuel] enabled=%d state=%s grams=%u percent=", enabled(Feature::Fuel),
                fuel_scale::state_text(fuel.state), fuel.grams);
  if (fuel_pct == fuel_scale::kNoPercent) {
    Serial.print("none");
  } else {
    Serial.printf("%u", fuel_pct);
  }
  Serial.printf(" count=%ld empty=%ld per_kg=%ld full_g=%u pins=%u,%u\n",
                static_cast<long>(current_count), static_cast<long>(fuel_calibration.empty_count),
                static_cast<long>(fuel_calibration.counts_per_kilogram), fuel_full_grams,
                pins::kScaleData, pins::kScaleClock);
  const fuel_flow::Reading flow = current_flow_reading();
  Serial.printf("[flow] enabled=%d state=%s ml_min=%u used_ml=%u pulses=%lu per_litre=%lu pin=%u "
                "window_pulses=%lu window_ms=%lu\n",
                enabled(Feature::Flow), fuel_flow::state_text(flow.state), flow.ml_per_min,
                flow.used_ml, static_cast<unsigned long>(flow_total_pulses()),
                static_cast<unsigned long>(flow_pulses_per_litre), pins::kFlowPulse,
                static_cast<unsigned long>(flow_last_window_pulses),
                static_cast<unsigned long>(flow_last_elapsed_ms));
}

void print_help() {
  Serial.println(
      "status | help | save   (save keeps rpm, button, knob, led, link, temp, volts, wind, fuel and flow for power-up)");
  Serial.println(
      "enable <ign|starter|servo|rpm|button|knob|led|link|temp|volts|wind|fuel|flow> | disable <same>");
  Serial.println("ign on|off | starter on|off | start | start off | stop");
  Serial.println("throttle <width_us> | throttle idle");
  Serial.println("limit idle|max <width_us> | limit caught|soft|hard <rpm>");
  Serial.println("pulse <hz>   (0 stops the test pulse)");
  Serial.println("rpm source plug|sensor");
  Serial.println("fuel empty | fuel weight <grams> | fuel full");
  Serial.println("flow factor <1..10000000> | flow zero | flow measured <1..65535>");
  Serial.println("flow check <mL> (preview only) | flow clear (remove saved calibration)");
  Serial.println("wind factor <1..65535>   (tenth of a millimetre of wind per pulse)");
  Serial.println("relay level low|high | relay check | relay ok");
  Serial.println("  relay level resets approval; relay check enables outputs now; relay ok saves approval");
  Serial.println("link peer <aa:bb:cc:dd:ee:ff> | link peer none | link mac");
  Serial.println("log <safety|link|rpm|knob> on|off");
}

bool parse_number(const char* text, uint32_t& value) {
  if (text == nullptr || *text == '\0') return false;
  char* end = nullptr;
  const unsigned long parsed = strtoul(text, &end, 10);
  if (*end != '\0') return false;
  value = static_cast<uint32_t>(parsed);
  return true;
}

bool parse_mac(const char* text, uint8_t* mac) {
  unsigned int parts[6];
  if (text == nullptr) return false;
  if (sscanf(text, "%x:%x:%x:%x:%x:%x", &parts[0], &parts[1], &parts[2], &parts[3], &parts[4],
             &parts[5]) != 6) {
    return false;
  }
  for (int index = 0; index < 6; ++index) {
    if (parts[index] > 0xFF) return false;
    mac[index] = static_cast<uint8_t>(parts[index]);
  }
  return true;
}

bool find_feature(const char* name, Feature& feature) {
  if (name == nullptr) return false;
  for (size_t index = 0; index < kFeatureCount; ++index) {
    if (strcmp(name, kFeatureNames[index]) == 0) {
      feature = static_cast<Feature>(index);
      return true;
    }
  }
  return false;
}

void report(const char* what, engine::Verdict verdict) {
  Serial.printf("%s: %s\n", what, engine::verdict_text(verdict));
}

void save_limits() {
  settings_store.putUShort("idle_us", limits.throttle_idle_us);
  settings_store.putUShort("max_us", limits.throttle_max_us);
  settings_store.putUInt("caught", limits.caught_rpm);
  settings_store.putUInt("soft", limits.soft_overspeed_rpm);
  settings_store.putUInt("hard", limits.hard_overspeed_rpm);
}

void load_settings() {
  limits.throttle_idle_us = settings_store.getUShort("idle_us", limits.throttle_idle_us);
  limits.throttle_max_us = settings_store.getUShort("max_us", limits.throttle_max_us);
  limits.caught_rpm = settings_store.getUInt("caught", limits.caught_rpm);
  limits.soft_overspeed_rpm = settings_store.getUInt("soft", limits.soft_overspeed_rpm);
  limits.hard_overspeed_rpm = settings_store.getUInt("hard", limits.hard_overspeed_rpm);
  relay_active_level = settings_store.getBool("relay_high", false) ? HIGH : LOW;
  relay_check_passed = settings_store.getBool("relay_ok", false);
  rpm_from_sensor = settings_store.getBool("rpm_sensor", false);
  limits.crank_limit_ms = settings_store.getUShort("crank_s", starter_setting::kCrankSecondsDefault) *
                          starter_setting::kMsPerSecond;
  limits.rest_ms = settings_store.getUShort("rest_s", starter_setting::kRestSecondsDefault) *
                   starter_setting::kMsPerSecond;
  starter_tries = settings_store.getUChar("tries", starter_setting::kTriesUnlimited);
  apply_starter_tries();
  rpm_guard = settings_store.getBool("rpm_guard", false);
  const uint16_t saved_wind_factor =
      settings_store.getUShort("wind_factor", wind_speed::kCupSensorTenthMmPerPulse);
  wind_tenth_mm_per_pulse =
      saved_wind_factor >= 1 ? saved_wind_factor : wind_speed::kCupSensorTenthMmPerPulse;
  fuel_calibration.empty_count = settings_store.getInt("fuel_empty", 0);
  fuel_calibration.counts_per_kilogram = settings_store.getInt("fuel_per_kg", 0);
  fuel_full_grams = settings_store.getUShort("fuel_full_g", 0);
  const uint32_t saved_flow_ppl = settings_store.getUInt("flow_ppl", 0);
  flow_pulses_per_litre =
      saved_flow_ppl <= fuel_flow::kHighestPulsesPerLitre ? saved_flow_ppl : 0;
  peer_known = settings_store.getBytes("peer", peer_mac, sizeof(peer_mac)) == sizeof(peer_mac);
}

constexpr size_t kTelemetryFeatureCount = 8;

uint8_t feature_bits() {
  uint8_t bits = 0;
  for (size_t index = 0; index < kTelemetryFeatureCount; ++index) {
    if (feature_enabled[index]) bits = static_cast<uint8_t>(bits | (1u << index));
  }
  return bits;
}

constexpr uint16_t kRestorableFeatures =
    (1u << static_cast<uint8_t>(Feature::Rpm)) | (1u << static_cast<uint8_t>(Feature::Button)) |
    (1u << static_cast<uint8_t>(Feature::Knob)) | (1u << static_cast<uint8_t>(Feature::Led)) |
    (1u << static_cast<uint8_t>(Feature::Link)) | (1u << static_cast<uint8_t>(Feature::Temp)) |
    (1u << static_cast<uint8_t>(Feature::Volts)) | (1u << static_cast<uint8_t>(Feature::Wind)) |
    (1u << static_cast<uint8_t>(Feature::Fuel)) | (1u << static_cast<uint8_t>(Feature::Flow));

uint16_t restorable_feature_bits() {
  uint16_t bits = 0;
  for (size_t index = 0; index < kFeatureCount; ++index) {
    if (feature_enabled[index]) bits = static_cast<uint16_t>(bits | (1u << index));
  }
  return static_cast<uint16_t>(bits & kRestorableFeatures);
}

bool remote_may_switch(Feature feature) {
  return feature == Feature::Rpm || feature == Feature::Button || feature == Feature::Led ||
         feature == Feature::Temp || feature == Feature::Volts || feature == Feature::Wind ||
         feature == Feature::Fuel || feature == Feature::Flow;
}

engine::Verdict switch_feature_remotely(uint16_t index, bool on) {
  if (index >= kFeatureCount) return engine::Verdict::RefusedUnknown;
  const Feature feature = static_cast<Feature>(index);
  if (!remote_may_switch(feature)) return engine::Verdict::RefusedUnknown;
  if (!on) {
    disable_feature(feature);
    return engine::Verdict::Accepted;
  }
  if (feature == Feature::Flow && enabled(feature)) return engine::Verdict::Accepted;
  return enable_feature(feature) ? engine::Verdict::Accepted : engine::Verdict::RefusedFeatureOff;
}

void save_boot_profile() {
  const uint16_t bits = restorable_feature_bits();
  settings_store.putUChar("boot_features", static_cast<uint8_t>(bits & 0xFFu));
  settings_store.putBool("boot_temp", enabled(Feature::Temp));
  settings_store.putBool("boot_volts", enabled(Feature::Volts));
  settings_store.putBool("boot_wind", enabled(Feature::Wind));
  settings_store.putBool("boot_fuel", enabled(Feature::Fuel));
  settings_store.putBool("boot_flow", enabled(Feature::Flow));
  Serial.print("save: at power-up this board will enable ");
  bool any = false;
  for (size_t index = 0; index < kFeatureCount; ++index) {
    if ((bits & (1u << index)) == 0) continue;
    Serial.print(any ? "," : "");
    Serial.print(kFeatureNames[index]);
    any = true;
  }
  if (!any) Serial.print("nothing");
  Serial.println("; ign, starter, servo and the test pulse never start enabled");
}

void restore_boot_profile() {
  uint16_t bits = settings_store.getUChar("boot_features", 0);
  if (settings_store.getBool("boot_temp", false)) {
    bits = static_cast<uint16_t>(bits | (1u << static_cast<uint8_t>(Feature::Temp)));
  }
  if (settings_store.getBool("boot_volts", false)) {
    bits = static_cast<uint16_t>(bits | (1u << static_cast<uint8_t>(Feature::Volts)));
  }
  if (settings_store.getBool("boot_wind", false)) {
    bits = static_cast<uint16_t>(bits | (1u << static_cast<uint8_t>(Feature::Wind)));
  }
  if (settings_store.getBool("boot_fuel", false)) {
    bits = static_cast<uint16_t>(bits | (1u << static_cast<uint8_t>(Feature::Fuel)));
  }
  if (settings_store.getBool("boot_flow", false)) {
    bits = static_cast<uint16_t>(bits | (1u << static_cast<uint8_t>(Feature::Flow)));
  }
  bits = static_cast<uint16_t>(bits & kRestorableFeatures);
  for (size_t index = 0; index < kFeatureCount; ++index) {
    if ((bits & (1u << index)) != 0) enable_feature(static_cast<Feature>(index));
  }
  settings_store.remove("boot_pulse_hz");
}

void handle_limit(const char* which, const char* amount) {
  uint32_t value = 0;
  if (which == nullptr || !parse_number(amount, value)) {
    Serial.println("usage: limit idle|max <width_us> | limit caught|soft|hard <rpm>");
    return;
  }
  if (strcmp(which, "idle") == 0 || strcmp(which, "max") == 0) {
    if (value < 500 || value > 2500) {
      Serial.println("limit: width must be 500..2500 us");
      return;
    }
    const uint16_t width_us = static_cast<uint16_t>(value);
    const uint16_t idle_us = strcmp(which, "idle") == 0 ? width_us : limits.throttle_idle_us;
    const uint16_t max_us = strcmp(which, "max") == 0 ? width_us : limits.throttle_max_us;
    if (idle_us >= max_us) {
      Serial.println("limit: idle must be below max");
      return;
    }
    limits.throttle_idle_us = idle_us;
    limits.throttle_max_us = max_us;
  } else if (strcmp(which, "caught") == 0) {
    limits.caught_rpm = value;
  } else if (strcmp(which, "soft") == 0) {
    limits.soft_overspeed_rpm = value;
  } else if (strcmp(which, "hard") == 0) {
    limits.hard_overspeed_rpm = value;
  } else {
    Serial.println("limit: unknown name");
    return;
  }
  if (!(limits.caught_rpm < limits.soft_overspeed_rpm &&
        limits.soft_overspeed_rpm < limits.hard_overspeed_rpm)) {
    Serial.println("limit: warning, expected caught < soft < hard");
  }
  save_limits();
  Serial.println("limit: saved");
}

void handle_link(const char* action, const char* argument) {
  if (action != nullptr && strcmp(action, "mac") == 0) {
    Serial.print("link mac: ");
    print_own_mac();
    Serial.println();
    return;
  }
  if (action != nullptr && strcmp(action, "peer") == 0 && argument != nullptr) {
    if (strcmp(argument, "none") == 0) {
      forget_radio_peer();
      peer_known = false;
      settings_store.remove("peer");
      Serial.println("link peer: cleared");
      return;
    }
    uint8_t mac[6];
    if (!parse_mac(argument, mac)) {
      Serial.println("link peer: expected aa:bb:cc:dd:ee:ff");
      return;
    }
    forget_radio_peer();
    memcpy(peer_mac, mac, sizeof(peer_mac));
    peer_known = true;
    settings_store.putBytes("peer", peer_mac, sizeof(peer_mac));
    register_radio_peer();
    Serial.println("link peer: saved");
    return;
  }
  Serial.println("usage: link peer <mac> | link peer none | link mac");
}

void handle_line(char* line) {
  char* cursor = nullptr;
  for (char* scan = line; *scan != '\0'; ++scan) *scan = static_cast<char>(tolower(*scan));
  const char* first = strtok_r(line, " \t", &cursor);
  const char* second = strtok_r(nullptr, " \t", &cursor);
  const char* third = strtok_r(nullptr, " \t", &cursor);
  if (first == nullptr) return;

  if (strcmp(first, "status") == 0) return print_status();
  if (strcmp(first, "help") == 0) return print_help();
  if (strcmp(first, "save") == 0) return save_boot_profile();

  if (strcmp(first, "enable") == 0 || strcmp(first, "disable") == 0) {
    Feature feature;
    if (!find_feature(second, feature)) {
      Serial.println(
          "usage: enable|disable <ign|starter|servo|rpm|button|knob|led|link|temp|volts|wind|fuel|flow>");
      return;
    }
    if (strcmp(first, "enable") == 0) {
      const bool ok = enabled(feature) || enable_feature(feature);
      Serial.printf("%s: %s\n", second, ok ? "enabled" : "could not enable");
    } else {
      if (enabled(feature)) disable_feature(feature);
      Serial.printf("%s: disabled\n", second);
    }
    return;
  }

  if (strcmp(first, "ign") == 0 && second != nullptr) {
    if (strcmp(second, "on") == 0) return report("ign on", submit_local(engine::CommandKind::IgnitionOn));
    if (strcmp(second, "off") == 0) return report("ign off", submit_local(engine::CommandKind::IgnitionOff));
  }
  if (strcmp(first, "starter") == 0 && second != nullptr) {
    if (strcmp(second, "on") == 0) return report("starter on", submit_local(engine::CommandKind::JogOn));
    if (strcmp(second, "off") == 0) return report("starter off", submit_local(engine::CommandKind::JogOff));
  }
  if (strcmp(first, "start") == 0 && second != nullptr && strcmp(second, "off") == 0) {
    return report("start off", submit_local(engine::CommandKind::StartRelease));
  }
  if (strcmp(first, "start") == 0) return report("start", submit_local(engine::CommandKind::Start));
  if (strcmp(first, "stop") == 0) return report("stop", submit_local(engine::CommandKind::Stop));

  if (strcmp(first, "throttle") == 0 && second != nullptr) {
    if (strcmp(second, "idle") == 0) {
      return report("throttle idle", submit_local(engine::CommandKind::ThrottleIdle));
    }
    uint32_t width_us = 0;
    if (parse_number(second, width_us) && width_us <= 2500) {
      return report("throttle", submit_local(engine::CommandKind::ThrottleSet,
                                             static_cast<uint16_t>(width_us)));
    }
    Serial.println("usage: throttle <width_us> | throttle idle");
    return;
  }

  if (strcmp(first, "limit") == 0) return handle_limit(second, third);

  if (strcmp(first, "pulse") == 0) {
    uint32_t hz = 0;
    if (!parse_number(second, hz) || hz > 1000) {
      Serial.println("usage: pulse <hz>   (0..1000)");
      return;
    }
    start_test_pulse(hz);
    Serial.printf("pulse: %lu per second, %lu rpm\n", static_cast<unsigned long>(test_pulse_hz),
                  static_cast<unsigned long>(test_pulse_hz * 60));
    return;
  }

  if (strcmp(first, "rpm") == 0 && second != nullptr && strcmp(second, "source") == 0 &&
      third != nullptr) {
    if (strcmp(third, "plug") == 0 || strcmp(third, "sensor") == 0) {
      rpm_from_sensor = strcmp(third, "sensor") == 0;
      settings_store.putBool("rpm_sensor", rpm_from_sensor);
      Serial.printf("rpm source: %s\n", third);
      return;
    }
  }

  if (strcmp(first, "fuel") == 0) {
    if (second != nullptr && strcmp(second, "empty") == 0) {
      set_fuel_empty(true);
      return;
    }
    if (second != nullptr && strcmp(second, "full") == 0) {
      set_fuel_full(true);
      return;
    }
    if (second != nullptr && strcmp(second, "weight") == 0) {
      uint32_t grams = 0;
      if (!parse_number(third, grams)) {
        Serial.println("usage: fuel weight <1..65535>");
        return;
      }
      set_fuel_weight(grams, true);
      return;
    }
    Serial.println("usage: fuel empty | fuel weight <grams> | fuel full");
    return;
  }

  if (strcmp(first, "wind") == 0) {
    uint32_t factor = 0;
    if (second != nullptr && strcmp(second, "factor") == 0 && parse_number(third, factor)) {
      set_wind_factor(factor, true);
      return;
    }
    Serial.println("usage: wind factor <1..65535>");
    return;
  }

  if (strcmp(first, "flow") == 0) {
    if (second != nullptr && strcmp(second, "zero") == 0) {
      zero_flow_used(true);
      return;
    }
    if (second != nullptr && strcmp(second, "clear") == 0 && third == nullptr) {
      if (store_flow_factor(0)) Serial.println("flow clear: calibration removed; pulse count retained");
      return;
    }
    if (second != nullptr && strcmp(second, "factor") == 0) {
      uint32_t per_litre = 0;
      if (!parse_number(third, per_litre)) {
        Serial.println("usage: flow factor <1..10000000>");
        return;
      }
      set_flow_factor(per_litre, true);
      return;
    }
    if (second != nullptr && (strcmp(second, "measured") == 0 || strcmp(second, "check") == 0)) {
      uint32_t millilitres = 0;
      if (!parse_number(third, millilitres) || strtok_r(nullptr, " \t", &cursor) != nullptr) {
        Serial.println("usage: flow check|measured <1..65535>");
        return;
      }
      measure_flow(millilitres, strcmp(second, "measured") == 0, true);
      return;
    }
    Serial.println("usage: flow factor <1..10000000> | flow zero | flow check|measured <mL> | flow clear");
    return;
  }

  if (strcmp(first, "relay") == 0 && second != nullptr && strcmp(second, "level") == 0 &&
      third != nullptr) {
    if (enabled(Feature::Ignition) || enabled(Feature::Starter)) {
      Serial.println("relay level: disable ign and starter first");
      return;
    }
    if (strcmp(third, "low") == 0 || strcmp(third, "high") == 0) {
      if (!settings_store.putBool("relay_ok", false)) {
        Serial.println("relay level: could not clear boot approval; keep loads isolated");
        return;
      }
      relay_check_running = false;
      relay_check_passed = false;
      const bool active_high = strcmp(third, "high") == 0;
      if (!settings_store.putBool("relay_high", active_high)) {
        Serial.println("relay level: approval cleared but polarity not saved; keep loads isolated");
        return;
      }
      relay_active_level = active_high ? HIGH : LOW;
      Serial.printf("relay level: active %s, relay check must be passed again\n", third);
      return;
    }
  }

  if (strcmp(first, "relay") == 0 && second != nullptr && strcmp(second, "check") == 0) {
    return report("relay check", begin_relay_check());
  }

  if (strcmp(first, "relay") == 0 && second != nullptr && strcmp(second, "ok") == 0) {
    return report("relay ok", confirm_relay_check());
  }

  if (strcmp(first, "link") == 0) return handle_link(second, third);

  if (strcmp(first, "log") == 0 && second != nullptr && third != nullptr) {
    for (size_t index = 0; index < kLogTagCount; ++index) {
      if (strcmp(second, kLogTagNames[index]) == 0) {
        log_enabled[index] = strcmp(third, "on") == 0;
        Serial.printf("log %s: %s\n", second, log_enabled[index] ? "on" : "off");
        return;
      }
    }
  }

  Serial.println("unknown command, type help");
}

void read_console() {
  while (Serial.available() > 0) {
    const int incoming = Serial.read();
    if (incoming < 0) return;
    if (incoming == '\r' || incoming == '\n') {
      if (console_length > 0) {
        console_line[console_length] = '\0';
        console_length = 0;
        handle_line(console_line);
      }
      continue;
    }
    if (console_length + 1 < sizeof(console_line)) {
      console_line[console_length++] = static_cast<char>(incoming);
    }
  }
}

engine::Command command_from_frame(const peerlink::ControlFrame& frame) {
  engine::Command command;
  command.source = engine::Source::Remote;
  command.throttle_us = frame.value;
  const uint8_t last_kind = static_cast<uint8_t>(engine::CommandKind::StartRelease);
  command.kind = frame.kind <= last_kind ? static_cast<engine::CommandKind>(frame.kind)
                                         : engine::CommandKind::None;
  return command;
}

void drain_radio() {
  if (!radio_started || radio_queue == nullptr) return;
  RadioItem item;
  while (xQueueReceive(radio_queue, &item, 0) == pdTRUE) {
    if (!peer_known || memcmp(item.mac, peer_mac, sizeof(peer_mac)) != 0) {
      frames_ignored += 1;
      continue;
    }
    peerlink::ControlFrame frame;
    if (!peerlink::decode(item.bytes, item.length, frame)) {
      frames_bad += 1;
      continue;
    }
    frames_received += 1;
    const peerlink::Reception reception =
        peerlink::receive(edge_link, frame, millis(), timing::kFreshMs);
    switch (reception) {
      case peerlink::Reception::Ignored:
        frames_ignored += 1;
        break;
      case peerlink::Reception::Adopted:
        if (logging(LogTag::Link)) {
          Serial.printf("[link] new control session %08lx\n",
                        static_cast<unsigned long>(edge_link.control_boot));
        }
        break;
      case peerlink::Reception::Heard:
        heartbeat_pending = true;
        break;
      case peerlink::Reception::Apply: {
        heartbeat_pending = true;
        const engine::Command command = command_from_frame(frame);
        engine::Verdict verdict = engine::Verdict::RefusedUnknown;
        if (frame.kind == peerlink::BoardRelayCheck) {
          verdict = begin_relay_check();
        } else if (frame.kind == peerlink::BoardRelayOk) {
          verdict = confirm_relay_check();
        } else if (frame.kind == peerlink::BoardFeatureOn) {
          verdict = switch_feature_remotely(frame.value, true);
        } else if (frame.kind == peerlink::BoardFeatureOff) {
          verdict = switch_feature_remotely(frame.value, false);
        } else if (frame.kind == peerlink::BoardSave) {
          save_boot_profile();
          verdict = engine::Verdict::Accepted;
        } else if (frame.kind == peerlink::BoardRpmSource) {
          rpm_from_sensor = frame.value != 0;
          settings_store.putBool("rpm_sensor", rpm_from_sensor);
          verdict = engine::Verdict::Accepted;
        } else if (frame.kind == peerlink::BoardCrankLimit) {
          verdict = set_crank_seconds(frame.value);
        } else if (frame.kind == peerlink::BoardRestTime) {
          verdict = set_rest_seconds(frame.value);
        } else if (frame.kind == peerlink::BoardMaxAttempts) {
          verdict = set_starter_tries(frame.value);
        } else if (frame.kind == peerlink::BoardRpmGuard) {
          verdict = set_rpm_guard(frame.value != 0);
        } else if (frame.kind == peerlink::BoardFuelEmpty) {
          verdict = set_fuel_empty(false);
        } else if (frame.kind == peerlink::BoardFuelWeight) {
          verdict = set_fuel_weight(frame.value, false);
        } else if (frame.kind == peerlink::BoardFuelFull) {
          verdict = set_fuel_full(false);
        } else if (frame.kind == peerlink::BoardWindFactor) {
          verdict = set_wind_factor(frame.value, false);
        } else if (frame.kind == peerlink::BoardFlowFactor) {
          verdict = set_flow_factor(frame.value, false);
        } else if (frame.kind == peerlink::BoardFlowZero) {
          verdict = zero_flow_used(false);
        } else if (frame.kind == peerlink::BoardFlowMeasured) {
          verdict = measure_flow(frame.value, true, false);
        } else if (command.kind != engine::CommandKind::None) {
          verdict = submit(command);
        }
        edge_link.last_verdict = static_cast<uint8_t>(verdict);
        if (logging(LogTag::Link)) {
          Serial.printf("[link] command %lu kind=%u: %s\n",
                        static_cast<unsigned long>(frame.command_id), frame.kind,
                        engine::verdict_text(verdict));
        }
        break;
      }
    }
  }
}

void sample_button() {
  if (!enabled(Feature::Button)) return;
  const uint32_t now_ms = millis();
  const bool raw = digitalRead(pins::kStopButton) == LOW;
  if (raw != button_raw_last) {
    button_raw_last = raw;
    button_changed_ms = now_ms;
  }
  if ((now_ms - button_changed_ms) >= timing::kButtonDebounceMs) button_pressed = raw;
}

void sample_knob() {
  if (!enabled(Feature::Knob)) return;
  const uint32_t now_ms = millis();
  if ((now_ms - knob_sampled_ms) < timing::kKnobEveryMs) return;
  knob_sampled_ms = now_ms;
  const uint32_t raw = analogRead(pins::kKnob);
  const uint32_t span_us = limits.throttle_max_us - limits.throttle_idle_us;
  const uint16_t width_us =
      static_cast<uint16_t>(limits.throttle_idle_us + (raw * span_us) / 4095u);
  const uint16_t change_us = width_us > knob_width_us ? width_us - knob_width_us
                                                      : knob_width_us - width_us;
  if (change_us < timing::kKnobDeadbandUs) return;
  knob_width_us = width_us;
  if (logging(LogTag::Knob)) Serial.printf("[knob] width_us=%u\n", knob_width_us);
  if (width_us <= limits.throttle_idle_us + timing::kKnobDeadbandUs) {
    submit_local(engine::CommandKind::ThrottleIdle);
  } else {
    submit_local(engine::CommandKind::ThrottleSet, width_us);
  }
}

uint16_t read_max6675_word() {
  digitalWrite(pins::kTempSck, LOW);
  digitalWrite(pins::kTempCs, LOW);
  delayMicroseconds(timing::kTempHalfClockUs);
  uint16_t word = 0;
  for (int bit = 15; bit >= 0; --bit) {
    if (digitalRead(pins::kTempSo) == HIGH) {
      word = static_cast<uint16_t>(word | (1u << bit));
    }
    digitalWrite(pins::kTempSck, HIGH);
    delayMicroseconds(timing::kTempHalfClockUs);
    digitalWrite(pins::kTempSck, LOW);
    delayMicroseconds(timing::kTempHalfClockUs);
  }
  digitalWrite(pins::kTempCs, HIGH);
  return word;
}

void sample_temp() {
  if (!enabled(Feature::Temp)) return;
  const uint32_t now_ms = millis();
  if (!thermocouple::read_due(temp_sample, now_ms, temp_settings)) return;
  temp_sample.word = read_max6675_word();
  temp_sample.taken_ms = millis();
  temp_sample.taken = true;
}

uint32_t read_mean_mv(uint8_t pin) {
  uint32_t sum_mv = 0;
  for (uint8_t read = 0; read < timing::kVoltsReadsPerSample; ++read) {
    sum_mv += analogReadMilliVolts(pin);
  }
  return sum_mv / timing::kVoltsReadsPerSample;
}

void sample_volts() {
  if (!enabled(Feature::Volts)) return;
  const uint32_t now_ms = millis();
  if (volts_sampled && (now_ms - volts_sampled_ms) < timing::kVoltsEveryMs) return;
  cdi_pin_mv = read_mean_mv(pins::kCdiVolts);
  servo_pin_mv = read_mean_mv(pins::kServoVolts);
  volts_sampled_ms = now_ms;
  volts_sampled = true;
}

void sample_wind() {
  if (!enabled(Feature::Wind)) return;
  const uint32_t now_ms = millis();
  const uint32_t elapsed_ms = now_ms - wind_window_ms;
  if (elapsed_ms < timing::kWindWindowMs) return;
  portENTER_CRITICAL(&wind_counter.guard);
  const uint32_t pulses = wind_counter.window_pulses;
  wind_counter.window_pulses = 0;
  portEXIT_CRITICAL(&wind_counter.guard);
  wind_window_ms = now_ms;
  wind_reading = wind_speed::interpret(true, pulses, elapsed_ms, wind_tenth_mm_per_pulse);
}

void sample_flow() {
  if (!enabled(Feature::Flow)) return;
  const uint32_t now_ms = millis();
  const uint32_t elapsed_ms = now_ms - flow_window_ms;
  if (elapsed_ms < timing::kFlowWindowMs) return;
  portENTER_CRITICAL(&flow_counter.guard);
  const uint32_t pulses = flow_counter.window_pulses;
  flow_counter.window_pulses = 0;
  portEXIT_CRITICAL(&flow_counter.guard);
  flow_window_ms = now_ms;
  flow_last_window_pulses = pulses;
  flow_last_elapsed_ms = elapsed_ms;
}

uint8_t clock_hx711_bit() {
  portENTER_CRITICAL(&hx711_guard);
  digitalWrite(pins::kScaleClock, HIGH);
  delayMicroseconds(timing::kScaleHalfClockUs);
  const uint8_t bit = digitalRead(pins::kScaleData) == HIGH ? 1u : 0u;
  digitalWrite(pins::kScaleClock, LOW);
  portEXIT_CRITICAL(&hx711_guard);
  delayMicroseconds(timing::kScaleHalfClockUs);
  return bit;
}

uint32_t read_hx711_word() {
  uint32_t raw = 0;
  for (int bit = 0; bit < 24; ++bit) {
    raw = (raw << 1) | clock_hx711_bit();
  }
  clock_hx711_bit();
  return raw & fuel_scale::kRawMask;
}

void sample_fuel() {
  if (!enabled(Feature::Fuel)) return;
  const uint32_t now_ms = millis();
  if (fuel_sampler.polled && (now_ms - fuel_sampler.polled_ms) < timing::kScalePollEveryMs) return;
  fuel_sampler.polled = true;
  fuel_sampler.polled_ms = now_ms;
  if (digitalRead(pins::kScaleData) == HIGH) return;
  const uint32_t raw = read_hx711_word();
  const uint32_t taken_ms = millis();
  if (fuel_scale::railed(raw)) {
    fuel_sampler.sample = {true, raw, taken_ms};
    return;
  }
  const int32_t count = fuel_scale::signed_count(raw);
  if (fuel_sampler.count_used == FuelSampler::kWindowSize) {
    fuel_sampler.count_sum -= fuel_sampler.counts[fuel_sampler.count_next];
  } else {
    fuel_sampler.count_used += 1;
  }
  fuel_sampler.counts[fuel_sampler.count_next] = count;
  fuel_sampler.count_sum += count;
  fuel_sampler.count_next = (fuel_sampler.count_next + 1) % FuelSampler::kWindowSize;
  const int32_t mean_count =
      static_cast<int32_t>(fuel_sampler.count_sum / static_cast<int64_t>(fuel_sampler.count_used));
  fuel_sampler.sample = {true, static_cast<uint32_t>(mean_count) & fuel_scale::kRawMask, taken_ms};
}

void send_telemetry() {
  if (!radio_started || !peer_known) return;
  const uint32_t now_ms = millis();
  if ((now_ms - telemetry_sent_ms) < timing::kTelemetryEveryMs) return;
  telemetry_sent_ms = now_ms;

  peerlink::TelemetryFrame frame;
  frame.edge_boot = edge_link.boot;
  frame.tick_ms = now_ms;
  frame.control_boot = edge_link.control_boot;
  frame.last_command_id = edge_link.last_command_id;
  frame.last_verdict = edge_link.last_verdict;
  frame.rpm = measured_rpm();
  frame.throttle_us = last_decision.throttle_us;
  uint8_t flags = 0;
  if (safety_state.ignition) flags |= peerlink::FlagIgnition;
  if (safety_state.latch) flags |= peerlink::FlagLatch;
  if (safety_state.locked) flags |= peerlink::FlagLocked;
  if (peerlink::alive(edge_link, now_ms, limits.link_timeout_ms)) flags |= peerlink::FlagLinkAlive;
  if (safety_state.throttle_open) flags |= peerlink::FlagThrottleOpen;
  if (button_pressed) flags |= peerlink::FlagButton;
  if (rpm_guard) flags |= peerlink::FlagRpmGuard;
  frame.flags = flags;
  frame.starter = static_cast<uint8_t>(safety_state.starter);
  frame.attempts = safety_state.attempts;
  frame.ignition_owner = static_cast<uint8_t>(safety_state.ignition_owner);
  frame.band = static_cast<uint8_t>(last_decision.band);
  frame.features = feature_bits();
  const uint32_t rest_left_ds = last_decision.rest_left_ms / 100;
  frame.rest_left_ds = static_cast<uint16_t>(rest_left_ds > 0xFFFF ? 0xFFFF : rest_left_ds);
  const thermocouple::Reading temp_reading =
      thermocouple::interpret(temp_sample, now_ms, temp_settings);
  frame.temp_state = static_cast<uint8_t>(temp_reading.state);
  frame.temp_quarter_c = temp_reading.quarter_c;
  frame.pulses = enabled(Feature::Rpm)
                     ? static_cast<uint16_t>(
                           snapshot_of(rpm_from_sensor ? sensor_channel : plug_channel).accepted)
                     : 0;
  const supply_voltage::Reading cdi = cdi_reading();
  const supply_voltage::Reading servo = servo_reading();
  const wind_speed::Reading wind = current_wind_reading();
  const fuel_scale::Reading fuel = current_fuel_reading(now_ms);
  frame.sensor_states = sensor_states::pack(cdi.state, servo.state, wind.state, fuel.state);
  frame.cdi_mv = cdi.millivolts;
  frame.servo_mv = servo.millivolts;
  frame.wind_cm_s = wind.cm_per_s;
  frame.fuel_grams = fuel.grams;
  frame.fuel_percent = fuel.state == fuel_scale::State::Ok
                           ? fuel_scale::percent_of_full(fuel.grams, fuel_full_grams)
                           : fuel_scale::kNoPercent;
  const fuel_flow::Reading flow = current_flow_reading();
  frame.flow_state = static_cast<uint8_t>(flow.state);
  frame.flow_ml_min = flow.ml_per_min;
  frame.flow_used_ml = flow.used_ml;

  uint8_t bytes[peerlink::kMaxFrameSize];
  const size_t length = peerlink::encode(frame, bytes);
  if (esp_now_send(peer_mac, bytes, length) != ESP_OK) telemetry_failed += 1;
}

void blink_pulse_led() {
  if (!enabled(Feature::Led)) return;
  const uint32_t now_ms = millis();
  const uint32_t count = pulse_led_count;
  if (count != pulse_led_seen) {
    pulse_led_seen = count;
    digitalWrite(pins::kPulseLed, HIGH);
    pulse_led_off_at_ms = now_ms + timing::kLedOnMs;
  } else if (static_cast<int32_t>(now_ms - pulse_led_off_at_ms) >= 0) {
    digitalWrite(pins::kPulseLed, LOW);
  }
}

void log_rpm() {
  if (!logging(LogTag::Rpm) || !enabled(Feature::Rpm)) return;
  const uint32_t now_ms = millis();
  if ((now_ms - rpm_logged_ms) < timing::kRpmLogEveryMs) return;
  rpm_logged_ms = now_ms;
  Serial.printf("[rpm] plug=%lu sensor=%lu\n", static_cast<unsigned long>(rpm_of(plug_channel)),
                static_cast<unsigned long>(rpm_of(sensor_channel)));
}

void setup() {
  Serial.begin(timing::kConsoleBaud);
#if ARDUINO_USB_MODE && ARDUINO_USB_CDC_ON_BOOT
  Serial.setTxTimeoutMs(0);
#endif
  settings_store.begin("edge", false);
  load_settings();
  uint32_t boot = esp_random();
  if (boot == 0) boot = 1;
  edge_link.boot = boot;
  last_decision.throttle_us = limits.throttle_idle_us;
  restore_boot_profile();
  if (relay_check_passed) enable_engine_outputs();
  enableLoopWDT();
  Serial.println();
  Serial.printf("edge ready, boot %08lx, ign, starter and servo %s, type help\n",
                static_cast<unsigned long>(edge_link.boot),
                relay_check_passed ? "ENABLED (relay check passed)" : "released");
}

void loop() {
  read_console();
  drain_radio();
  sample_button();
  sample_knob();
  run_safety(engine::Command{});
  sample_temp();
  sample_volts();
  sample_wind();
  sample_fuel();
  sample_flow();
  send_telemetry();
  blink_pulse_led();
  log_rpm();
}
