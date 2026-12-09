<!-- kb {"topic": "Bluetooth audio sink choice (Classic A2DP vs LE Audio) and ESP32 A2DP sink", "applies_to": "ESP32-WROOM|ESP32-WROVER|nRF5340|QCC5|MAX98357|A2DP", "kind": ["schematic", "process"], "sources": [
 {"id": "IDF-A2DP", "title": "ESP-IDF example bluedroid/classic_bt/a2dp_sink_stream README (master)", "url": "https://github.com/espressif/esp-idf/tree/master/examples/bluetooth/bluedroid/classic_bt/a2dp_sink_stream", "retrieved": "2026-12-09", "verified": true},
 {"id": "IDF-A2DP-AAC", "title": "ESP-IDF example bluedroid/classic_bt/a2dp_sink_stream_aac README (master)", "url": "https://github.com/espressif/esp-idf/tree/master/examples/bluetooth/bluedroid/classic_bt/a2dp_sink_stream_aac", "retrieved": "2026-12-09", "verified": true},
 {"id": "ESP32E-DS", "title": "ESP32-WROOM-32E/32UE datasheet v2.1", "url": "https://www.espressif.com/sites/default/files/documentation/esp32-wroom-32e_esp32-wroom-32ue_datasheet_en.pdf", "retrieved": "2026-12-09", "verified": true},
 {"id": "NRF-ADK", "title": "Nordic nRF5340 Audio DK product page", "url": "https://www.nordicsemi.com/Products/Development-hardware/nRF5340-Audio-DK", "retrieved": "2026-12-09", "verified": true},
 {"id": "APPLE-FORUM", "title": "Apple Developer Forums: iOS and macOS support of Bluetooth LC3 (community answer)", "url": "https://developer.apple.com/forums/thread/829759", "retrieved": "2026-12-09", "verified": false}
]} -->
# Bluetooth audio sink

## Schematic
- [S] The original ESP32 (e.g. ESP32-WROOM-32E) has Bluetooth 4.2 BR/EDR + BLE, so it can be a Classic A2DP sink; ESP32-S3/C3/C6 have no BR/EDR. (src: ESP32E-DS sec. Features / Bluetooth)
- [S] ESP-IDF A2DP sink example default I2S pins on ESP32: GPIO26 BCK, GPIO27 LRCK, GPIO25 DATA (changeable in menuconfig). (src: IDF-A2DP sec. Hardware Required)
- [S] ESP-IDF master also has an A2DP sink example that decodes SBC and AAC in software (external codec path + esp_audio_codec). (src: IDF-A2DP-AAC sec. intro)
- [S] nRF5340 Audio DK pairs the nRF5340 (LE Audio, LC3) with a Cirrus Logic CS47L63 codec: an LE Audio design needs an external DAC/codec plus amplifier. (src: NRF-ADK sec. product overview)

## Process
- [P] iPhones do not stream LE Audio / LC3 to third-party speakers (iOS uses AAC/SBC over Classic A2DP; LE Audio only for MFi hearing aids) - re-check with each iOS release (unverified). (src: APPLE-FORUM)
