#include <Arduino.h>
#include <Preferences.h>
#include <WiFi.h>
#include <esp_mac.h>
#include <esp_now.h>
#include <esp_wifi.h>

#include "engine_safety.h"
#include "link_control.h"
#include "link_frame.h"

namespace pins {
constexpr uint8_t kCommandButton = 0;
}

namespace timing {
constexpr uint32_t kButtonDebounceMs = 30;
constexpr uint32_t kHeartbeatEveryMs = 100;
constexpr uint32_t kWatchEveryMs = 1000;
constexpr uint8_t kRadioChannel = 1;
constexpr uint32_t kConsoleBaud = 115200;
}

struct RadioItem {
  uint8_t mac[6];
  uint8_t length;
  uint8_t bytes[peerlink::kMaxFrameSize];
};

const char* const kFeatureNames[8] = {"ign",    "starter", "servo", "rpm",
                                      "button", "knob",    "led",   "link"};

Preferences settings_store;
peerlink::ControlLink control_link;
peerlink::Timing link_timing;
peerlink::TelemetryFrame last_telemetry;
QueueHandle_t radio_queue = nullptr;

bool radio_started = false;
bool peer_known = false;
uint8_t peer_mac[6] = {};
bool telemetry_seen = false;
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
  Serial.println();
}

bool telemetry_changed(const peerlink::TelemetryFrame& before,
                       const peerlink::TelemetryFrame& after) {
  return before.flags != after.flags || before.starter != after.starter ||
         before.band != after.band || before.features != after.features ||
         before.attempts != after.attempts || before.throttle_us != after.throttle_us ||
         before.ignition_owner != after.ignition_owner || before.edge_boot != after.edge_boot;
}

void report_result(const peerlink::CommandResult& result) {
  if (result.outcome == peerlink::Outcome::Acked) {
    Serial.printf("%s: %s\n", kind_text(result.kind),
                  engine::verdict_text(static_cast<engine::Verdict>(result.verdict)));
  } else if (result.outcome == peerlink::Outcome::NoAnswer) {
    Serial.printf("%s: no answer from the edge, it was not carried out later\n",
                  kind_text(result.kind));
  }
}

void issue_kind(uint8_t kind, uint16_t value);

void issue_command(engine::CommandKind kind, uint16_t value = 0) {
  issue_kind(static_cast<uint8_t>(kind), value);
}

void issue_kind(uint8_t kind, uint16_t value) {
  if (!peer_known) {
    Serial.println("refused: no edge address set, use: link peer <mac>");
    return;
  }
  if (!peerlink::alive(control_link, millis(), link_timing)) {
    Serial.println("refused: the edge is not answering");
    return;
  }
  peerlink::ControlFrame frame;
  if (!peerlink::issue(control_link, kind, value, millis(), frame)) {
    Serial.println("refused: the edge has not been heard yet");
    return;
  }
  send_frame(frame);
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
  Serial.printf("[button] sending %s\n", ignition_on ? "ign off" : "ign on");
  issue_command(ignition_on ? engine::CommandKind::IgnitionOff : engine::CommandKind::IgnitionOn);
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
}

void print_help() {
  Serial.println("status | help | watch on|off");
  Serial.println("ign on|off | start | stop");
  Serial.println("relay check | relay ok   (relay check enables the edge outputs, relay ok keeps them for every power-up)");
  Serial.println("throttle <width_us> | throttle idle");
  Serial.println("link peer <aa:bb:cc:dd:ee:ff> | link peer none | link mac");
  Serial.println("log frames on|off");
  Serial.println("BOOT button: sends ign on, or ign off when the edge reports ignition on");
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

void handle_line(char* line) {
  char* cursor = nullptr;
  for (char* scan = line; *scan != '\0'; ++scan) *scan = static_cast<char>(tolower(*scan));
  const char* first = strtok_r(line, " \t", &cursor);
  const char* second = strtok_r(nullptr, " \t", &cursor);
  const char* third = strtok_r(nullptr, " \t", &cursor);
  if (first == nullptr) return;

  if (strcmp(first, "status") == 0) return print_status();
  if (strcmp(first, "help") == 0) return print_help();

  if (strcmp(first, "watch") == 0 && second != nullptr) {
    watch_enabled = strcmp(second, "on") == 0;
    Serial.printf("watch: %s\n", watch_enabled ? "on" : "off");
    return;
  }

  if (strcmp(first, "ign") == 0 && second != nullptr) {
    if (strcmp(second, "on") == 0) return issue_command(engine::CommandKind::IgnitionOn);
    if (strcmp(second, "off") == 0) return issue_command(engine::CommandKind::IgnitionOff);
  }
  if (strcmp(first, "starter") == 0 && second != nullptr) {
    if (strcmp(second, "on") == 0) return issue_command(engine::CommandKind::JogOn);
    if (strcmp(second, "off") == 0) return issue_command(engine::CommandKind::JogOff);
  }
  if (strcmp(first, "relay") == 0 && second != nullptr) {
    if (strcmp(second, "check") == 0) return issue_kind(peerlink::BoardRelayCheck, 0);
    if (strcmp(second, "ok") == 0) return issue_kind(peerlink::BoardRelayOk, 0);
  }
  if (strcmp(first, "start") == 0) return issue_command(engine::CommandKind::Start);
  if (strcmp(first, "stop") == 0) return issue_command(engine::CommandKind::Stop);

  if (strcmp(first, "throttle") == 0 && second != nullptr) {
    if (strcmp(second, "idle") == 0) return issue_command(engine::CommandKind::ThrottleIdle);
    uint32_t width_us = 0;
    if (parse_number(second, width_us) && width_us <= 2500) {
      return issue_command(engine::CommandKind::ThrottleSet, static_cast<uint16_t>(width_us));
    }
    Serial.println("usage: throttle <width_us> | throttle idle");
    return;
  }

  if (strcmp(first, "link") == 0) return handle_link(second, third);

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
    const bool changed = !telemetry_seen || telemetry_changed(last_telemetry, frame);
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
  const bool radio_ok = start_radio();
  if (radio_ok) register_radio_peer();
  enableLoopWDT();
  Serial.println();
  Serial.printf("control ready, boot %08lx, radio %s, type help\n",
                static_cast<unsigned long>(control_link.boot), radio_ok ? "on" : "FAILED");
}

void loop() {
  read_console();
  drain_radio();
  sample_command_button();
  service_link();
}
