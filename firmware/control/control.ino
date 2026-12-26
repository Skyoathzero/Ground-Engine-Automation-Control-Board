#include <Arduino.h>
#include <Preferences.h>
#include <WiFi.h>
#include <driver/gpio.h>
#include <esp_mac.h>
#include <esp_now.h>
#include <esp_wifi.h>

#include "engine_safety.h"
#include "lever_map.h"
#include "link_control.h"
#include "link_frame.h"
#include "operator_input.h"
#include "stand_sensors.h"
#include "thermocouple.h"

namespace pins {
constexpr uint8_t kCommandButton = 0;
constexpr uint8_t kKnobSignal = 4;
constexpr uint8_t kIgnitionSwitch = 12;
constexpr uint8_t kStarterButton = 13;
}

namespace timing {
constexpr uint32_t kButtonDebounceMs = 30;
constexpr uint32_t kHeartbeatEveryMs = 100;
constexpr uint32_t kWatchEveryMs = 1000;
constexpr uint8_t kRadioChannel = 1;
constexpr uint32_t kConsoleBaud = 115200;
}

namespace knob_sampling {
constexpr uint32_t kSampleEveryMs = 5;
constexpr uint8_t kReadsPerSample = 8;
constexpr uint8_t kWindowSamples = 20;
constexpr uint16_t kSteadyBandUs = 2;
}

namespace telemetry_step {
constexpr uint16_t kVoltsMv = 100;
constexpr uint16_t kWindCmS = 20;
constexpr uint16_t kFuelGrams = 5;
constexpr uint16_t kFlowMlMin = 5;
constexpr uint16_t kFlowUsedMl = 5;
}

struct KnobSampler {
  bool sampled;
  uint16_t fresh_mv;
  uint16_t window_mv[knob_sampling::kWindowSamples];
  uint8_t window_count;
  uint8_t window_next;
  uint32_t window_sum_mv;
  uint32_t sampled_ms;
  uint16_t steady_us;
  bool present;
};

struct DebouncedButton {
  uint8_t pin;
  bool raw_last;
  bool pressed;
  uint32_t changed_ms;
};

struct RadioItem {
  uint8_t mac[6];
  uint8_t length;
  uint8_t bytes[peerlink::kMaxFrameSize];
};

struct RemoteFeature {
  const char* name;
  uint16_t index;
};

struct RemoteSetting {
  const char* name;
  uint8_t kind;
};

constexpr RemoteFeature kRemoteFeatures[] = {{"rpm", 3},   {"button", 4}, {"led", 6},  {"temp", 8},
                                             {"volts", 9}, {"wind", 10},  {"fuel", 11}, {"flow", 12}};

const char* const kFeatureNames[8] = {"ign",    "starter", "servo", "rpm",
                                      "button", "knob",    "led",   "link"};

Preferences settings_store;
peerlink::ControlLink control_link;
peerlink::Timing link_timing;
peerlink::TelemetryFrame last_telemetry;
peerlink::TelemetryFrame last_printed_telemetry;
QueueHandle_t radio_queue = nullptr;

bool radio_started = false;
bool peer_known = false;
uint8_t peer_mac[6] = {};
bool telemetry_seen = false;
bool telemetry_printed = false;
bool link_was_alive = false;
bool watch_enabled = false;
bool log_frames = false;
uint32_t heartbeat_sent_ms = 0;
uint32_t watch_printed_ms = 0;
uint32_t frames_received = 0;
uint32_t frames_ignored = 0;
uint32_t frames_bad = 0;
volatile uint32_t frames_delivered = 0;
volatile uint32_t frames_unanswered = 0;
uint32_t sends_failed = 0;
bool button_raw_last = false;
bool button_pressed = false;
uint32_t button_changed_ms = 0;
char console_line[96];
size_t console_length = 0;
bool inputs_enabled = false;
operator_input::Settings operator_settings;
operator_input::State operator_state;
operator_input::Input operator_seen;
DebouncedButton ignition_switch = {pins::kIgnitionSwitch, false, false, 0};
DebouncedButton starter_button = {pins::kStarterButton, false, false, 0};
operator_input::ScreenIgnition screen_ignition_asked = operator_input::ScreenIgnition::None;
bool screen_hold_asked = false;
uint32_t screen_hold_refreshed_ms = 0;
bool starter_button_down = false;
bool switch_stop_tracked = false;
uint32_t switch_stop_id = 0;
bool knob_command_tracked = false;
uint32_t knob_command_id = 0;
bool knob_command_unconfirmed = false;
constexpr uint8_t kNoKnobRefusalShown = 0xFF;
constexpr uint8_t kKnobNoAnswerShown = 0xFE;
uint8_t knob_refusal_shown = kNoKnobRefusalShown;
KnobSampler knob_sampler = {};
operator_input::KnobVoltage knob_voltage;
constexpr char kLeverKey[] = "lever_map_v1";
operator_input::LeverMap lever_map{};
bool lever_configured = false;

operator_input::KnobReading map_knob(uint16_t mv) {
  if (!lever_configured) return operator_input::knob_reading(mv, knob_voltage);
  return operator_input::matched_knob(mv, knob_voltage, lever_map);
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
  if (radio_queue == nullptr || length <= 0 ||
      length > static_cast<int>(peerlink::kMaxFrameSize)) {
    return;
  }
  RadioItem item;
  memcpy(item.mac, info->src_addr, sizeof(item.mac));
  item.length = static_cast<uint8_t>(length);
  memcpy(item.bytes, data, item.length);
  xQueueSend(radio_queue, &item, 0);
}

void print_mac(const uint8_t* mac) {
  Serial.printf("%02X:%02X:%02X:%02X:%02X:%02X", mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
}

void print_own_mac() {
  uint8_t mac[6] = {};
  esp_read_mac(mac, ESP_MAC_WIFI_STA);
  print_mac(mac);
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

void send_frame(const peerlink::ControlFrame& frame) {
  if (!radio_started || !peer_known) return;
  uint8_t bytes[peerlink::kMaxFrameSize];
  const size_t length = peerlink::encode(frame, bytes);
  if (esp_now_send(peer_mac, bytes, length) != ESP_OK) sends_failed += 1;
}

const char* kind_text(uint8_t kind) {
  if (kind == peerlink::BoardRelayCheck) return "relay check";
  if (kind == peerlink::BoardRelayOk) return "relay ok";
  if (kind == peerlink::BoardFeatureOn) return "edge enable";
  if (kind == peerlink::BoardFeatureOff) return "edge disable";
  if (kind == peerlink::BoardSave) return "edge save";
  if (kind == peerlink::BoardRpmSource) return "edge rpm";
  if (kind == peerlink::BoardCrankLimit) return "edge crank";
  if (kind == peerlink::BoardRestTime) return "edge rest";
  if (kind == peerlink::BoardMaxAttempts) return "edge tries";
  if (kind == peerlink::BoardRpmGuard) return "edge guard";
  if (kind == peerlink::BoardFuelEmpty) return "edge fuel empty";
  if (kind == peerlink::BoardFuelWeight) return "edge fuel weight";
  if (kind == peerlink::BoardFuelFull) return "edge fuel full";
  if (kind == peerlink::BoardWindFactor) return "edge wind factor";
  if (kind == peerlink::BoardFlowFactor) return "edge flow factor";
  if (kind == peerlink::BoardFlowZero) return "edge flow zero";
  if (kind == peerlink::BoardFlowMeasured) return "edge flow measured";
  switch (static_cast<engine::CommandKind>(kind)) {
    case engine::CommandKind::None: return "none";
    case engine::CommandKind::IgnitionOn: return "ign on";
    case engine::CommandKind::IgnitionOff: return "ign off";
    case engine::CommandKind::Start: return "start";
    case engine::CommandKind::Stop: return "stop";
    case engine::CommandKind::JogOn: return "starter on";
    case engine::CommandKind::JogOff: return "starter off";
    case engine::CommandKind::ThrottleSet: return "throttle";
    case engine::CommandKind::ThrottleIdle: return "throttle idle";
    case engine::CommandKind::StartRelease: return "start off";
  }
  return "?";
}

void print_features(uint8_t bits) {
  bool any = false;
  for (uint8_t index = 0; index < 8; ++index) {
    if ((bits & (1u << index)) == 0) continue;
    Serial.print(any ? "," : "");
    Serial.print(kFeatureNames[index]);
    any = true;
  }
  if (!any) Serial.print("none");
}

const char* temp_state_text(uint8_t state) {
  if (state > static_cast<uint8_t>(thermocouple::State::Stale)) return "?";
  return thermocouple::state_text(static_cast<thermocouple::State>(state));
}

void print_telemetry(const peerlink::TelemetryFrame& frame) {
  Serial.printf(
      "[edge] rpm=%lu engine=%s ign=%d owner=%s starter=%s throttle_us=%u latch=%d locked=%d "
      "tries=%u rest_s=%u.%u sees_me=%d features=",
      static_cast<unsigned long>(frame.rpm),
      engine::band_text(static_cast<engine::RpmBand>(frame.band)),
      (frame.flags & peerlink::FlagIgnition) != 0,
      engine::owner_text(static_cast<engine::Owner>(frame.ignition_owner)),
      engine::starter_text(static_cast<engine::StarterState>(frame.starter)), frame.throttle_us,
      (frame.flags & peerlink::FlagLatch) != 0, (frame.flags & peerlink::FlagLocked) != 0,
      frame.attempts, frame.rest_left_ds / 10, frame.rest_left_ds % 10,
      (frame.flags & peerlink::FlagLinkAlive) != 0);
  print_features(frame.features);
  Serial.printf(" guard=%d pulses=%u temp=%s", (frame.flags & peerlink::FlagRpmGuard) != 0,
                frame.pulses, temp_state_text(frame.temp_state));
  if (frame.temp_state == static_cast<uint8_t>(thermocouple::State::Ok)) {
    Serial.printf(":%u.%02u", frame.temp_quarter_c / 4, (frame.temp_quarter_c % 4) * 25);
  }
  const supply_voltage::State cdi_state = sensor_states::cdi_of(frame.sensor_states);
  const supply_voltage::State servo_state = sensor_states::servo_of(frame.sensor_states);
  const wind_speed::State wind_state = sensor_states::wind_of(frame.sensor_states);
  const fuel_scale::State fuel_state = sensor_states::fuel_of(frame.sensor_states);
  Serial.printf(" cdi_mv=%s", supply_voltage::state_text(cdi_state));
  if (cdi_state == supply_voltage::State::Ok) Serial.printf(":%u", frame.cdi_mv);
  Serial.printf(" servo_mv=%s", supply_voltage::state_text(servo_state));
  if (servo_state == supply_voltage::State::Ok) Serial.printf(":%u", frame.servo_mv);
  Serial.printf(" wind_cms=%s", wind_speed::state_text(wind_state));
  if (wind_state == wind_speed::State::Ok) Serial.printf(":%u", frame.wind_cm_s);
  Serial.printf(" fuel_g=%s", fuel_scale::state_text(fuel_state));
  if (fuel_state == fuel_scale::State::Ok) {
    if (frame.fuel_percent == fuel_scale::kNoPercent) {
      Serial.printf(":%u:none", frame.fuel_grams);
    } else {
      Serial.printf(":%u:%u", frame.fuel_grams, frame.fuel_percent);
    }
  }
  const fuel_flow::State flow_state = fuel_flow::state_of(frame.flow_state);
  Serial.printf(" flow_ml=%s", fuel_flow::state_text(flow_state));
  if (flow_state == fuel_flow::State::Ok) {
    Serial.printf(":%u:%u", frame.flow_ml_min, frame.flow_used_ml);
  }
  Serial.println();
  last_printed_telemetry = frame;
  telemetry_printed = true;
}

uint16_t abs_diff(uint16_t a, uint16_t b) { return a > b ? a - b : b - a; }

bool telemetry_changed(const peerlink::TelemetryFrame& before,
                       const peerlink::TelemetryFrame& after) {
  const bool cdi_moved = sensor_states::cdi_of(after.sensor_states) == supply_voltage::State::Ok &&
                         abs_diff(before.cdi_mv, after.cdi_mv) >= telemetry_step::kVoltsMv;
  const bool servo_moved =
      sensor_states::servo_of(after.sensor_states) == supply_voltage::State::Ok &&
      abs_diff(before.servo_mv, after.servo_mv) >= telemetry_step::kVoltsMv;
  const bool wind_moved = sensor_states::wind_of(after.sensor_states) == wind_speed::State::Ok &&
                          abs_diff(before.wind_cm_s, after.wind_cm_s) >= telemetry_step::kWindCmS;
  const bool fuel_moved =
      sensor_states::fuel_of(after.sensor_states) == fuel_scale::State::Ok &&
      (abs_diff(before.fuel_grams, after.fuel_grams) >= telemetry_step::kFuelGrams ||
       before.fuel_percent != after.fuel_percent);
  const fuel_flow::State flow_before = fuel_flow::state_of(before.flow_state);
  const fuel_flow::State flow_after = fuel_flow::state_of(after.flow_state);
  const bool flow_moved =
      flow_before != flow_after ||
      (flow_after == fuel_flow::State::Ok &&
       (abs_diff(before.flow_ml_min, after.flow_ml_min) >= telemetry_step::kFlowMlMin ||
        abs_diff(before.flow_used_ml, after.flow_used_ml) >= telemetry_step::kFlowUsedMl));
  return before.flags != after.flags || before.starter != after.starter ||
         before.band != after.band || before.features != after.features ||
         before.attempts != after.attempts || before.throttle_us != after.throttle_us ||
         before.ignition_owner != after.ignition_owner || before.edge_boot != after.edge_boot ||
         before.temp_state != after.temp_state ||
         (after.rpm == 0 && before.pulses != after.pulses) ||
         before.sensor_states != after.sensor_states || cdi_moved || servo_moved || wind_moved ||
         fuel_moved || flow_moved;
}

void report_result(const peerlink::CommandResult& result) {
  const bool from_knob = knob_command_tracked && result.id == knob_command_id &&
                         result.outcome != peerlink::Outcome::None;
  const bool accepted = result.outcome == peerlink::Outcome::Acked &&
                        static_cast<engine::Verdict>(result.verdict) == engine::Verdict::Accepted;
  if (from_knob) {
    knob_command_tracked = false;
    if (accepted) {
      knob_refusal_shown = kNoKnobRefusalShown;
      return;
    }
    knob_command_unconfirmed = true;
    const uint8_t refusal = result.outcome == peerlink::Outcome::NoAnswer ? kKnobNoAnswerShown
                                                                          : result.verdict;
    if (refusal == knob_refusal_shown) return;
    knob_refusal_shown = refusal;
  }
  if (result.outcome == peerlink::Outcome::Acked) {
    Serial.printf("%s: %s\n", kind_text(result.kind),
                  engine::verdict_text(static_cast<engine::Verdict>(result.verdict)));
  } else if (result.outcome == peerlink::Outcome::NoAnswer) {
    Serial.printf("%s: no answer from the edge, it was not carried out later\n",
                  kind_text(result.kind));
  }
}

bool issue_kind(uint8_t kind, uint16_t value);

bool issue_command(engine::CommandKind kind, uint16_t value = 0) {
  return issue_kind(static_cast<uint8_t>(kind), value);
}

bool issue_kind(uint8_t kind, uint16_t value) {
  if (!peer_known) {
    Serial.println("refused: no edge address set, use: link peer <mac>");
    return false;
  }
  if (!peerlink::alive(control_link, millis(), link_timing)) {
    Serial.println("refused: the edge is not answering");
    return false;
  }
  peerlink::ControlFrame frame;
  if (!peerlink::issue(control_link, kind, value, millis(), frame)) {
    Serial.println("refused: the edge has not been heard yet");
    return false;
  }
  send_frame(frame);
  return true;
}

bool sample_button(DebouncedButton& button, uint32_t now_ms) {
  const bool raw = digitalRead(button.pin) == LOW;
  if (raw != button.raw_last) {
    button.raw_last = raw;
    button.changed_ms = now_ms;
  }
  if ((now_ms - button.changed_ms) >= timing::kButtonDebounceMs) button.pressed = raw;
  return button.pressed;
}

operator_input::PendingOwner pending_owner() {
  if (!control_link.pending) return operator_input::PendingOwner::None;
  if (switch_stop_tracked && control_link.pending_id == switch_stop_id) {
    return operator_input::PendingOwner::SwitchStop;
  }
  if (knob_command_tracked && control_link.pending_id == knob_command_id) {
    return operator_input::PendingOwner::Knob;
  }
  return operator_input::PendingOwner::Button;
}

bool knob_idle_setting_allowed(uint32_t idle_below_us) {
  return idle_below_us >= operator_input::kKnobIdleBelowLowestUs &&
         idle_below_us <= operator_input::kKnobIdleBelowHighestUs;
}

void seed_button(DebouncedButton& button) {
  button.raw_last = digitalRead(button.pin) == LOW;
  button.pressed = button.raw_last;
  button.changed_ms = millis();
}

void set_inputs_enabled(bool enabled) {
  if (enabled == inputs_enabled) return;
  inputs_enabled = enabled;
  if (enabled) {
    pinMode(pins::kIgnitionSwitch, INPUT_PULLUP);
    pinMode(pins::kStarterButton, INPUT_PULLUP);
    seed_button(ignition_switch);
    seed_button(starter_button);
    analogSetPinAttenuation(pins::kKnobSignal, ADC_11db);
    analogReadMilliVolts(pins::kKnobSignal);
    gpio_pullup_en(static_cast<gpio_num_t>(pins::kKnobSignal));
    knob_sampler = {};
    knob_sampler.present = true;
  }
}

uint16_t knob_smoothed_mv() {
  if (knob_sampler.window_count == 0) return 0;
  return static_cast<uint16_t>(knob_sampler.window_sum_mv / knob_sampler.window_count);
}

void sample_knob(uint32_t now_ms) {
  const bool due = !knob_sampler.sampled ||
                   (now_ms - knob_sampler.sampled_ms) >= knob_sampling::kSampleEveryMs;
  if (!due) return;
  uint32_t sum_mv = 0;
  for (uint8_t read = 0; read < knob_sampling::kReadsPerSample; ++read) {
    sum_mv += analogReadMilliVolts(pins::kKnobSignal);
  }
  const uint32_t fresh_mv =
      min<uint32_t>(sum_mv / knob_sampling::kReadsPerSample, operator_input::kKnobHighestReadingMv);
  if (knob_sampler.window_count == knob_sampling::kWindowSamples) {
    knob_sampler.window_sum_mv -= knob_sampler.window_mv[knob_sampler.window_next];
  } else {
    ++knob_sampler.window_count;
  }
  knob_sampler.window_mv[knob_sampler.window_next] = static_cast<uint16_t>(fresh_mv);
  knob_sampler.window_sum_mv += fresh_mv;
  knob_sampler.window_next =
      static_cast<uint8_t>((knob_sampler.window_next + 1) % knob_sampling::kWindowSamples);
  knob_sampler.fresh_mv = static_cast<uint16_t>(fresh_mv);
  knob_sampler.sampled_ms = now_ms;
  knob_sampler.sampled = true;
}

operator_input::KnobReading read_knob(uint32_t now_ms) {
  sample_knob(now_ms);
  const auto fresh = map_knob(knob_sampler.fresh_mv);
  const auto smoothed = map_knob(knob_smoothed_mv());
  const bool present = fresh.present && smoothed.present;
  if (!present && knob_sampler.present) {
    Serial.printf("[inputs] knob: reading %u mV is in the broken-wire range, throttle goes to idle. "
                  "Check the three knob wires\n",
                  knob_sampler.fresh_mv);
  }
  knob_sampler.present = present;
  if (!present) return {false, 0};
  const uint16_t moved_us = smoothed.width_us > knob_sampler.steady_us
                                ? smoothed.width_us - knob_sampler.steady_us
                                : knob_sampler.steady_us - smoothed.width_us;
  const uint16_t end_us = lever_configured ? lever_map.end_us : operator_input::kKnobFullWidthUs;
  const bool at_an_end = smoothed.width_us == operator_input::kKnobIdleWidthUs ||
                         smoothed.width_us == end_us;
  if (moved_us >= knob_sampling::kSteadyBandUs || at_an_end) {
    knob_sampler.steady_us = smoothed.width_us;
  }
  return {true, knob_sampler.steady_us};
}

void service_inputs() {
  const uint32_t now_ms = millis();
  operator_input::Input input;
  input.now_ms = now_ms;
  input.enabled = inputs_enabled;
  input.alive = peer_known && peerlink::alive(control_link, now_ms, link_timing);
  if (inputs_enabled) {
    input.ignition_switch = sample_button(ignition_switch, now_ms);
    starter_button_down = sample_button(starter_button, now_ms);
    screen_hold_asked = operator_input::screen_hold_active(screen_hold_asked,
                                                           now_ms - screen_hold_refreshed_ms);
    input.starter_button = starter_button_down || screen_hold_asked;
    const operator_input::KnobReading knob = read_knob(now_ms);
    input.knob_width_us = knob.width_us;
    input.knob = operator_input::classify_knob(knob.present, knob.width_us,
                                               now_ms - knob_sampler.sampled_ms, operator_settings);
  } else {
    starter_button_down = false;
    screen_hold_asked = false;
  }
  const bool knob_command_replaced = knob_command_tracked && control_link.pending &&
                                     control_link.pending_id != knob_command_id;
  if (knob_command_replaced) {
    knob_command_tracked = false;
    knob_command_unconfirmed = true;
  }
  input.edge_ignition = telemetry_seen && (last_telemetry.flags & peerlink::FlagIgnition) != 0;
  input.edge_cranking = telemetry_seen && last_telemetry.starter ==
                                              static_cast<uint8_t>(engine::StarterState::Crank);
  input.pending = pending_owner();
  input.knob_unconfirmed = knob_command_unconfirmed;
  knob_command_unconfirmed = false;
  input.screen_ignition = screen_ignition_asked;
  screen_ignition_asked = operator_input::ScreenIgnition::None;
  operator_seen = input;

  const operator_input::Decision decision =
      operator_input::step(operator_state, operator_settings, input);
  switch (decision.kind) {
    case operator_input::Kind::None:
      return;
    case operator_input::Kind::IgnitionOn:
      Serial.println("[inputs] ignition wanted on: sending ign on");
      issue_command(engine::CommandKind::IgnitionOn);
      return;
    case operator_input::Kind::Stop:
      switch_stop_tracked = issue_command(engine::CommandKind::Stop);
      switch_stop_id = control_link.pending_id;
      if (switch_stop_tracked) Serial.println("[inputs] ignition wanted off: sending stop");
      return;
    case operator_input::Kind::Start:
      Serial.println("[inputs] starter held: sending start");
      issue_command(engine::CommandKind::Start);
      return;
    case operator_input::Kind::StartRelease:
      Serial.println("[inputs] starter let go: sending start off");
      issue_command(engine::CommandKind::StartRelease);
      return;
    case operator_input::Kind::ThrottleOpen:
    case operator_input::Kind::ThrottleIdle: {
      const bool open = decision.kind == operator_input::Kind::ThrottleOpen;
      const bool issued = open ? issue_command(engine::CommandKind::ThrottleSet, decision.width_us)
                               : issue_command(engine::CommandKind::ThrottleIdle);
      knob_command_tracked = issued;
      knob_command_id = control_link.pending_id;
      if (!issued) knob_command_unconfirmed = true;
      return;
    }
  }
}

void ask_ignition(bool on) {
  if (!inputs_enabled) {
    issue_command(on ? engine::CommandKind::IgnitionOn : engine::CommandKind::IgnitionOff);
    return;
  }
  if (on && !(peer_known && peerlink::alive(control_link, millis(), link_timing))) {
    Serial.println("refused: the edge is not answering");
    return;
  }
  if (on && !operator_seen.ignition_switch) {
    Serial.println("refused: the CDI switch is at O, flip it to I first");
    return;
  }
  screen_ignition_asked =
      on ? operator_input::ScreenIgnition::On : operator_input::ScreenIgnition::Off;
}

void ask_stop() {
  if (!inputs_enabled) {
    issue_command(engine::CommandKind::Stop);
    return;
  }
  screen_ignition_asked = operator_input::ScreenIgnition::Off;
  screen_hold_asked = false;
  switch_stop_tracked = issue_command(engine::CommandKind::Stop);
  switch_stop_id = control_link.pending_id;
}

void ask_crank(bool held) {
  if (!inputs_enabled) {
    issue_command(held ? engine::CommandKind::Start : engine::CommandKind::StartRelease);
    return;
  }
  screen_hold_asked = held;
  screen_hold_refreshed_ms = millis();
}

void sample_command_button() {
  const uint32_t now_ms = millis();
  const bool raw = digitalRead(pins::kCommandButton) == LOW;
  if (raw != button_raw_last) {
    button_raw_last = raw;
    button_changed_ms = now_ms;
  }
  if ((now_ms - button_changed_ms) < timing::kButtonDebounceMs) return;
  if (raw == button_pressed) return;
  button_pressed = raw;
  if (!button_pressed) return;
  const bool ignition_on =
      telemetry_seen && (last_telemetry.flags & peerlink::FlagIgnition) != 0;
  Serial.printf("[button] asking %s\n", ignition_on ? "ign off" : "ign on");
  ask_ignition(!ignition_on);
}

void print_status() {
  const uint32_t now_ms = millis();
  Serial.printf("[link] alive=%d peer=", peerlink::alive(control_link, now_ms, link_timing));
  if (peer_known) {
    print_mac(peer_mac);
  } else {
    Serial.print("none");
  }
  Serial.print(" own=");
  print_own_mac();
  Serial.printf(" channel=%u received=%lu ignored=%lu bad=%lu sent_delivered=%lu sent_unanswered=%lu "
                "send_failed=%lu pending=%d unauthenticated=1\n",
                radio_started ? radio_channel() : 0, static_cast<unsigned long>(frames_received),
                static_cast<unsigned long>(frames_ignored),
                static_cast<unsigned long>(frames_bad),
                static_cast<unsigned long>(frames_delivered),
                static_cast<unsigned long>(frames_unanswered),
                static_cast<unsigned long>(sends_failed), control_link.pending);
  if (telemetry_seen) {
    print_telemetry(last_telemetry);
  } else {
    Serial.println("[edge] nothing heard yet");
  }
  Serial.printf("[inputs] enabled=%d cdi_switch=%d starter_button=%d screen_hold=%d wanted=%d knob=%s "
                "knob_us=%u knob_mv=%u armed=%d told=%s idle_below_us=%u idle_below_mv=%u full_at_mv=%u fault_from_mv=%u "
                "lever=%s pins=%u,%u,%u\n",
                inputs_enabled, operator_seen.ignition_switch, starter_button_down,
                screen_hold_asked, operator_state.ignition_wanted,
                operator_input::knob_text(operator_seen.knob), operator_seen.knob_width_us,
                inputs_enabled ? knob_smoothed_mv() : 0, operator_state.armed,
                operator_input::told_text(operator_state.told),
                operator_settings.knob_idle_below_us,
                lever_configured ? lever_map.idle_mv : knob_voltage.idle_below_mv,
                lever_configured ? lever_map.end_mv : knob_voltage.full_at_mv, knob_voltage.fault_from_mv,
                !lever_configured ? "standard" :
                  (operator_input::valid_lever_map(lever_map, knob_voltage) ? "matched" : "invalid"),
                pins::kIgnitionSwitch,
                pins::kStarterButton, pins::kKnobSignal);
}

void print_help() {
  Serial.println("status | help | watch on|off");
  Serial.println("ign on|off | start | start off | stop   (start off lets the starter go and leaves ignition on)");
  Serial.println("with the inputs on: the CDI switch at O always means off; at I, ign off and stop hold until ign on or a flip of the switch;");
  Serial.println("  start cranks like the button but lets go by itself after 0.8 s, so repeat it while cranking");
  Serial.println("relay check | relay ok   (relay check enables the edge outputs, relay ok keeps them for every power-up)");
  Serial.println("throttle <width_us> | throttle idle");
  Serial.println("edge enable|disable <rpm|button|led|temp|volts|wind|fuel|flow> | edge save | edge rpm sensor|plug   (switches the edge's sensors on from here)");
  Serial.println("edge fuel empty | edge fuel weight <1..65535 g> | edge fuel full | edge wind factor <1..65535>");
  Serial.println("edge flow factor <1..65535> | edge flow zero | edge flow measured <1..65535 ml>");
  Serial.println("edge crank <1..120 s> | edge rest <0..60 s> | edge tries <0..50, 0 is no lock>   (starter limits, kept by the edge)");
  Serial.println("edge guard on|off   (on: the edge acts on RPM: lets the starter go when the engine runs, cuts ignition on overspeed or a lost signal)");
  Serial.println("link peer <aa:bb:cc:dd:ee:ff> | link peer none | link mac");
  Serial.println("log frames on|off");
  Serial.println("BOOT button: asks ign on, or ign off when the edge reports ignition on");
  Serial.println("enable inputs | disable inputs | save   (CDI switch, starter button and throttle knob)");
  Serial.println("knob idle <width_us>   (a knob width below this is idle, 1010 to 1500; the knob opens the throttle only after it was at idle)");
  Serial.println("knob full <millivolts>   (the knob reading that means full throttle, 1000 to 2600 in steps of 100; status shows the reading as knob_mv)");
  Serial.println("knob match <idle_mV> <mid_mV> <mid_us> <end_mV> <end_us> | knob match clear   (offline, effective after reboot)");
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

void configure_lever(const char* third, const char* fourth, char* cursor) {
  if (telemetry_seen || !inputs_enabled || !knob_sampler.sampled ||
      digitalRead(pins::kIgnitionSwitch) == LOW || digitalRead(pins::kStarterButton) == LOW ||
      knob_sampler.fresh_mv > knob_voltage.idle_below_mv || knob_smoothed_mv() > knob_voltage.idle_below_mv) {
    Serial.println("knob match: isolate the engine, power the control board alone with inputs on, rocker off, button released and knob at idle");
    return;
  }
  if (third && strcmp(third, "clear") == 0 && !fourth) {
    if (settings_store.isKey(kLeverKey) && !settings_store.remove(kLeverKey)) {
      Serial.println("knob match: could not clear calibration");
      return;
    }
    Serial.println("knob match: standard curve after control board reboot");
    return;
  }
  const char* fields[] = {third, fourth, strtok_r(nullptr, " \t", &cursor),
                          strtok_r(nullptr, " \t", &cursor), strtok_r(nullptr, " \t", &cursor)};
  uint16_t values[5];
  for (size_t index = 0; index < 5; ++index) {
    uint32_t value = 0;
    if (!parse_number(fields[index], value) || value > UINT16_MAX) {
      Serial.println("usage: knob match <idle_mV> <mid_mV> <mid_us> <end_mV> <end_us>");
      return;
    }
    values[index] = static_cast<uint16_t>(value);
  }
  const operator_input::LeverMap candidate{values[0], values[1], values[2], values[3], values[4]};
  if (strtok_r(nullptr, " \t", &cursor) || !operator_input::valid_lever_map(candidate, knob_voltage) ||
      candidate.middle_us < operator_settings.knob_idle_below_us) {
    Serial.println("knob match: invalid landmarks, idle threshold or slope");
    return;
  }
  if (settings_store.putBytes(kLeverKey, &candidate, sizeof(candidate)) != sizeof(candidate)) {
    Serial.println("knob match: calibration write failed");
    return;
  }
  Serial.println("knob match: saved for next control board boot; verify with engine isolated");
}

void handle_line(char* line) {
  char* cursor = nullptr;
  for (char* scan = line; *scan != '\0'; ++scan) *scan = static_cast<char>(tolower(*scan));
  const char* first = strtok_r(line, " \t", &cursor);
  const char* second = strtok_r(nullptr, " \t", &cursor);
  const char* third = strtok_r(nullptr, " \t", &cursor);
  const char* fourth = strtok_r(nullptr, " \t", &cursor);
  if (first == nullptr) return;

  if (strcmp(first, "status") == 0) return print_status();
  if (strcmp(first, "help") == 0) return print_help();

  if (strcmp(first, "watch") == 0 && second != nullptr) {
    watch_enabled = strcmp(second, "on") == 0;
    Serial.printf("watch: %s\n", watch_enabled ? "on" : "off");
    return;
  }

  if (strcmp(first, "ign") == 0 && second != nullptr) {
    if (strcmp(second, "on") == 0) return ask_ignition(true);
    if (strcmp(second, "off") == 0) return ask_ignition(false);
  }
  if (strcmp(first, "starter") == 0 && second != nullptr) {
    if (strcmp(second, "on") == 0) return void(issue_command(engine::CommandKind::JogOn));
    if (strcmp(second, "off") == 0) return void(issue_command(engine::CommandKind::JogOff));
  }
  if (strcmp(first, "relay") == 0 && second != nullptr) {
    if (strcmp(second, "check") == 0) return void(issue_kind(peerlink::BoardRelayCheck, 0));
    if (strcmp(second, "ok") == 0) return void(issue_kind(peerlink::BoardRelayOk, 0));
  }
  if (strcmp(first, "start") == 0 && second != nullptr && strcmp(second, "off") == 0) {
    return ask_crank(false);
  }
  if (strcmp(first, "start") == 0) return ask_crank(true);
  if (strcmp(first, "stop") == 0) return ask_stop();

  if (strcmp(first, "throttle") == 0 && second != nullptr) {
    if (strcmp(second, "idle") == 0) return void(issue_command(engine::CommandKind::ThrottleIdle));
    uint32_t width_us = 0;
    if (parse_number(second, width_us) && width_us <= 2500) {
      return void(issue_command(engine::CommandKind::ThrottleSet, static_cast<uint16_t>(width_us)));
    }
    Serial.println("usage: throttle <width_us> | throttle idle");
    return;
  }

  if (strcmp(first, "link") == 0) return handle_link(second, third);

  if (strcmp(first, "edge") == 0 && second != nullptr) {
    if (strcmp(second, "save") == 0) return void(issue_kind(peerlink::BoardSave, 0));
    if (strcmp(second, "rpm") == 0 && third != nullptr &&
        (strcmp(third, "sensor") == 0 || strcmp(third, "plug") == 0)) {
      return void(issue_kind(peerlink::BoardRpmSource, strcmp(third, "sensor") == 0 ? 1 : 0));
    }
    const bool on = strcmp(second, "enable") == 0;
    if ((on || strcmp(second, "disable") == 0) && third != nullptr) {
      for (const RemoteFeature& feature : kRemoteFeatures) {
        if (strcmp(third, feature.name) != 0) continue;
        return void(issue_kind(on ? peerlink::BoardFeatureOn : peerlink::BoardFeatureOff,
                               feature.index));
      }
    }
    constexpr RemoteSetting kRemoteSettings[] = {{"crank", peerlink::BoardCrankLimit},
                                                 {"rest", peerlink::BoardRestTime},
                                                 {"tries", peerlink::BoardMaxAttempts}};
    for (const RemoteSetting& setting : kRemoteSettings) {
      uint32_t amount = 0;
      if (strcmp(second, setting.name) == 0 && parse_number(third, amount) && amount <= UINT16_MAX) {
        return void(issue_kind(setting.kind, static_cast<uint16_t>(amount)));
      }
    }
    if (strcmp(second, "guard") == 0 && third != nullptr &&
        (strcmp(third, "on") == 0 || strcmp(third, "off") == 0)) {
      return void(issue_kind(peerlink::BoardRpmGuard, strcmp(third, "on") == 0 ? 1 : 0));
    }
    if (strcmp(second, "fuel") == 0 && third != nullptr) {
      if (strcmp(third, "empty") == 0) return void(issue_kind(peerlink::BoardFuelEmpty, 0));
      if (strcmp(third, "full") == 0) return void(issue_kind(peerlink::BoardFuelFull, 0));
      uint32_t grams = 0;
      if (strcmp(third, "weight") == 0 && parse_number(fourth, grams) && grams >= 1 &&
          grams <= UINT16_MAX) {
        return void(issue_kind(peerlink::BoardFuelWeight, static_cast<uint16_t>(grams)));
      }
    }
    if (strcmp(second, "wind") == 0 && third != nullptr && strcmp(third, "factor") == 0) {
      uint32_t factor = 0;
      if (parse_number(fourth, factor) && factor >= 1 && factor <= UINT16_MAX) {
        return void(issue_kind(peerlink::BoardWindFactor, static_cast<uint16_t>(factor)));
      }
    }
    if (strcmp(second, "flow") == 0 && third != nullptr) {
      if (strcmp(third, "zero") == 0) return void(issue_kind(peerlink::BoardFlowZero, 0));
      uint32_t value = 0;
      if (strcmp(third, "factor") == 0 && parse_number(fourth, value) && value >= 1 &&
          value <= UINT16_MAX) {
        return void(issue_kind(peerlink::BoardFlowFactor, static_cast<uint16_t>(value)));
      }
      if (strcmp(third, "measured") == 0 && parse_number(fourth, value) && value >= 1 &&
          value <= UINT16_MAX) {
        return void(issue_kind(peerlink::BoardFlowMeasured, static_cast<uint16_t>(value)));
      }
    }
    Serial.println("usage: edge enable|disable <rpm|button|led|temp|volts|wind|fuel|flow> | "
                   "edge save | edge rpm sensor|plug | edge crank|rest <seconds> | "
                   "edge tries <count> | edge guard on|off | "
                   "edge fuel empty|weight <grams>|full | edge wind factor <n> | "
                   "edge flow factor <1..65535>|zero|measured <1..65535>");
    return;
  }

  if ((strcmp(first, "enable") == 0 || strcmp(first, "disable") == 0) && second != nullptr &&
      strcmp(second, "inputs") == 0) {
    set_inputs_enabled(strcmp(first, "enable") == 0);
    Serial.printf("inputs: %s\n", inputs_enabled ? "enabled" : "disabled");
    return;
  }
  if (strcmp(first, "save") == 0) {
    settings_store.putBool("inputs", inputs_enabled);
    settings_store.putUShort("knob_idle", operator_settings.knob_idle_below_us);
    settings_store.putUShort("knob_full", knob_voltage.full_at_mv);
    Serial.printf("saved: inputs %s at power-up, knob idle below %u us, knob full at %u mV\n",
                  inputs_enabled ? "enabled" : "disabled", operator_settings.knob_idle_below_us,
                  knob_voltage.full_at_mv);
    return;
  }
  if (strcmp(first, "knob") == 0 && second && strcmp(second, "match") == 0) {
    return configure_lever(third, fourth, cursor);
  }
  if (strcmp(first, "knob") == 0 && second && lever_configured &&
      (strcmp(second, "full") == 0 || strcmp(second, "idle") == 0)) {
    Serial.println("knob: clear the matched profile and reboot before changing the standard curve");
    return;
  }
  if (strcmp(first, "knob") == 0 && second != nullptr && strcmp(second, "idle") == 0) {
    uint32_t width_us = 0;
    if (parse_number(third, width_us) && knob_idle_setting_allowed(width_us)) {
      operator_settings.knob_idle_below_us = static_cast<uint16_t>(width_us);
      Serial.printf("knob idle: below %u us\n", operator_settings.knob_idle_below_us);
      return;
    }
    Serial.println("usage: knob idle <width_us>   (1010 to 1500)");
    return;
  }
  if (strcmp(first, "knob") == 0 && second != nullptr && strcmp(second, "full") == 0) {
    uint32_t full_at_mv = 0;
    if (parse_number(third, full_at_mv) && operator_input::knob_full_level_allowed(full_at_mv)) {
      knob_voltage.full_at_mv = static_cast<uint16_t>(full_at_mv);
      Serial.printf("knob full: at %u mV\n", knob_voltage.full_at_mv);
      return;
    }
    Serial.println("usage: knob full <millivolts>   (1000 to 2600 in steps of 100)");
    return;
  }

  if (strcmp(first, "log") == 0 && second != nullptr && strcmp(second, "frames") == 0 &&
      third != nullptr) {
    log_frames = strcmp(third, "on") == 0;
    Serial.printf("log frames: %s\n", log_frames ? "on" : "off");
    return;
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

void drain_radio() {
  if (!radio_started || radio_queue == nullptr) return;
  RadioItem item;
  while (xQueueReceive(radio_queue, &item, 0) == pdTRUE) {
    if (!peer_known || memcmp(item.mac, peer_mac, sizeof(peer_mac)) != 0) {
      frames_ignored += 1;
      continue;
    }
    peerlink::TelemetryFrame frame;
    if (!peerlink::decode(item.bytes, item.length, frame)) {
      frames_bad += 1;
      continue;
    }
    frames_received += 1;
    const bool changed = !telemetry_printed || telemetry_changed(last_printed_telemetry, frame);
    const peerlink::CommandResult result = peerlink::hear(control_link, frame, millis());
    last_telemetry = frame;
    telemetry_seen = true;
    if (changed) print_telemetry(frame);
    if (log_frames) {
      Serial.printf("[frame] tick=%lu last_id=%lu\n", static_cast<unsigned long>(frame.tick_ms),
                    static_cast<unsigned long>(frame.last_command_id));
    }
    report_result(result);
  }
}

void service_link() {
  const uint32_t now_ms = millis();
  const bool alive_now = peerlink::alive(control_link, now_ms, link_timing);
  if (alive_now != link_was_alive) {
    link_was_alive = alive_now;
    Serial.println(alive_now ? "[link] edge is answering" : "[link] edge stopped answering");
  }

  peerlink::ControlFrame frame;
  if (peerlink::resend_due(control_link, now_ms, link_timing, frame)) send_frame(frame);
  report_result(peerlink::give_up_due(control_link, now_ms, link_timing));

  if ((now_ms - heartbeat_sent_ms) >= timing::kHeartbeatEveryMs) {
    heartbeat_sent_ms = now_ms;
    if (peerlink::heartbeat(control_link, frame)) send_frame(frame);
  }

  if (watch_enabled && telemetry_seen && (now_ms - watch_printed_ms) >= timing::kWatchEveryMs) {
    watch_printed_ms = now_ms;
    print_telemetry(last_telemetry);
  }
}

void setup() {
  Serial.begin(timing::kConsoleBaud);
#if ARDUINO_USB_MODE && ARDUINO_USB_CDC_ON_BOOT
  Serial.setTxTimeoutMs(0);
#endif
  pinMode(pins::kCommandButton, INPUT_PULLUP);
  settings_store.begin("control", false);
  peer_known = settings_store.getBytes("peer", peer_mac, sizeof(peer_mac)) == sizeof(peer_mac);
  uint32_t boot = esp_random();
  if (boot == 0) boot = 1;
  control_link.boot = boot;
  const uint16_t saved_idle_below_us =
      settings_store.getUShort("knob_idle", operator_settings.knob_idle_below_us);
  if (knob_idle_setting_allowed(saved_idle_below_us)) {
    operator_settings.knob_idle_below_us = saved_idle_below_us;
  }
  const uint16_t saved_full_at_mv = settings_store.getUShort("knob_full", knob_voltage.full_at_mv);
  if (operator_input::knob_full_level_allowed(saved_full_at_mv)) {
    knob_voltage.full_at_mv = saved_full_at_mv;
  }
  lever_configured = settings_store.isKey(kLeverKey);
  if (lever_configured &&
      (settings_store.getBytes(kLeverKey, &lever_map, sizeof(lever_map)) != sizeof(lever_map) ||
       !operator_input::valid_lever_map(lever_map, knob_voltage) ||
       lever_map.middle_us < operator_settings.knob_idle_below_us)) {
    lever_map = {};
    Serial.println("knob match: invalid saved calibration, knob unavailable");
  }
  set_inputs_enabled(settings_store.getBool("inputs", false));
  const bool radio_ok = start_radio();
  if (radio_ok) register_radio_peer();
  enableLoopWDT();
  Serial.println();
  Serial.printf("control ready, boot %08lx, radio %s, inputs %s, type help\n",
                static_cast<unsigned long>(control_link.boot), radio_ok ? "on" : "FAILED",
                inputs_enabled ? "enabled" : "disabled");
}

void loop() {
  read_console();
  drain_radio();
  sample_command_button();
  service_inputs();
  service_link();
}
