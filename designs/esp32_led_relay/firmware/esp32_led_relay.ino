// ESP32 LED + relay controller - Arduino IDE (board: "ESP32 Dev Module")
// BTN1 (GPIO34) toggles the LED (GPIO25); BTN2 (GPIO35) toggles the relay (GPIO26).
// Buttons are active-low with external 10k pull-ups + RC filter (GPIO34/35 have no internal pull-ups).
// Firmware debounce (30 ms stable time) is applied on top of the hardware RC.

const uint8_t PIN_BTN_LED = 34;   // input-only, external pull-up R7
const uint8_t PIN_BTN_RLY = 35;   // input-only, external pull-up R9
const uint8_t PIN_LED     = 25;   // LED D5 via R11 330R
const uint8_t PIN_RELAY   = 26;   // BC547 Q2 base via R12 1k (HIGH = relay ON, D7 lit)

const unsigned long DEBOUNCE_MS = 30;

struct Button {
  uint8_t pin;
  bool stable;            // debounced level (HIGH = released)
  bool lastRead;
  unsigned long changedAt;
};

Button btnLed = {PIN_BTN_LED, HIGH, HIGH, 0};
Button btnRly = {PIN_BTN_RLY, HIGH, HIGH, 0};
bool ledOn = false;
bool relayOn = false;

// Returns true once per press (debounced falling edge).
bool pressed(Button &b) {
  bool r = digitalRead(b.pin);
  unsigned long now = millis();
  if (r != b.lastRead) {
    b.lastRead = r;
    b.changedAt = now;
  }
  if ((now - b.changedAt) >= DEBOUNCE_MS && r != b.stable) {
    b.stable = r;
    return b.stable == LOW;
  }
  return false;
}

void setup() {
  digitalWrite(PIN_LED, LOW);
  digitalWrite(PIN_RELAY, LOW);
  pinMode(PIN_LED, OUTPUT);
  pinMode(PIN_RELAY, OUTPUT);
  pinMode(PIN_BTN_LED, INPUT);    // no INPUT_PULLUP on GPIO34-39
  pinMode(PIN_BTN_RLY, INPUT);
  btnLed.stable = btnLed.lastRead = digitalRead(PIN_BTN_LED);
  btnRly.stable = btnRly.lastRead = digitalRead(PIN_BTN_RLY);
  Serial.begin(115200);
  Serial.println("esp32_led_relay ready");
}

void loop() {
  if (pressed(btnLed)) {
    ledOn = !ledOn;
    digitalWrite(PIN_LED, ledOn ? HIGH : LOW);
    Serial.printf("LED %s\n", ledOn ? "ON" : "OFF");
  }
  if (pressed(btnRly)) {
    relayOn = !relayOn;
    digitalWrite(PIN_RELAY, relayOn ? HIGH : LOW);
    Serial.printf("RELAY %s\n", relayOn ? "ON" : "OFF");
  }
  delay(1);
}
