# Voice Bot Overview

## 1. Project Overview

The overview of this project is to develop an AI powered desktop companion. It is designed to provide natural voice interaction, expressive facial animation, and intelligent companionship through a combination of embedded systems and artificial intelligence.

## 2. Features

2.1 Facial Expression
- Natural blinking
- Emotional expression
- Listening animation
- Thinking animation
- Speaking animation

2.2 Voice Interaction
- Microphone input
- Audio recording
- Volume control
- Wake word detection
- Automatic Speech Recognition (ASR)
- Text-to-Speech (TTS)

2.3 Artificial Intelligence
- Natural language conversation
- Context-aware responses
- Conversation memory
- Emotion recognition
- Emotion-based facial expressions

2.4 Connectivity
- Wi-Fi connectivity
- WebSocket communication
- Real-time audio streaming

## 3. Hardware
- Microcontroller | ESP32-S3-N16R8
- Expansion Board | Goouuu S3 V1.7
- Display | 1.8-inch TFT LCD
- Microphone | NA
- Audio Amplifier | NA
- Speaker | TBD
- Power Supply | USB


## 4. Software & Technologies

| Category | Technology | Purpose |
|---|---|---|
| Programming Language | C++ | Firmware development |
| Framework | ESP-IDF | Embedded development |
| Operating System | FreeRTOS | Task management |
| Build System | CMake | Project compilation |
| Display Protocol | SPI | Display communication |
| Audio Protocol | I2S | Audio communication |
| Audio Format | PCM | Audio processing |
| Networking | Wi-Fi | Internet connectivity |
| Communication | WebSocket | Real-time communication |


## 5. System Architecture

5.1 Voice interation architecture 

1. Mircophone -> Audio Processing ->
Voice detection -> Network Communication -> Speech Recognition -> LLM -> Text to Speech -> Audio Playback -> Speaker

2. Voice Activity Detection -> Bot State Manager -> Face Animation -> LCD Display

3. LLM -> Bot State Manager -> Face Animation -> LCD Display


5.2 Firmware Architecture

Application Layer | Main application logic
State Management Layer | Robot behaviour and state transitions
Feature Layer | Additional user-facing functionalities
Voice Processing Layer | Audio processing and voice detection
Network Layer | Communication with external services
Hardware Abstraction Layer | Hardware drivers and peripheral control

5.3 Module Responsibilities

Display | LCD initialization and pixel transmission
Mircophone | Audio acqusition
Speaker | Audio playback and volume control
Face | Facial rendering
Eyes | Eye shape and appearance
Animation | Animation timing and movement
Voice | Audio processing and voice detection
Network | Network communication
Bot State | Robot state management and state transitions
Feature | Additional functionalities


5.4 State Transition

Booting | Initializing hardware
IDLE | Waiting for user interaction
Listening | Captuing user speech
Thinking | Processing user requests
Speaking | Playing generated speech 
Error | Handling system errors

## 6. Repository Structure

Current repository structure:

Voice-Bot/
├── firmware/
│   ├── main/
│   │   ├── assets/           # Static resources
│   │   ├── botState/         # State management
│   │   ├── devices/          # Hardware drivers
│   │   │   ├── display/
│   │   │   │   ├── display.cpp
│   │   │   │   ├── display.h
│   │   │   │   └── frame.h
│   │   │   ├── microphone/
│   │   │   ├── speaker/
│   │   │   └── board_config.h
│   │   ├── face/             # Facial expressions
│   │   │   ├── face.cpp
│   │   │   ├── face.h
│   │   │   ├── eyes.cpp
│   │   │   ├── eyes.h
│   │   │   ├── animation.cpp
│   │   │   └── animation.h
│   │   ├── feature/          # Additional features
│   │   ├── network/          # Network communication
│   │   ├── voice/            # Audio processing
│   │   ├── main.cpp          # Application entry point
│   │   └── CMakeLists.txt
│   └── CMakeLists.txt
├── docs/                     # Documentation
├── README.md
└── .gitignore

## 8. Configuration

How users can customize the robot without modifying its core logic 


8.3 Audio Configuration
- Sampling rate
- Bit depth
- Microphone channel
- Speaker volume
- Audio buffer size
- Voice detection thresholds

8.4 Network Configuration
- Wi-Fi credentials
- Server address
- WebSocket endpoint
- Connection timeout
- Reconnection interval

8.5 AI Configuration
- AI model selection
- API configuration
- System prompt
- Robot personality
- Voice selection
- Conversation history

## 9. Testing & Debugging

| Module | Test Method | Expected Result |
|---|---|---|
| Display | RGB Test | Correct color rendering |
| Animation | Blink Test | Natural blinking |
| Eye Movement | Direction Test | Left and right movement |
| Microphone | Audio Level Test | Detectable sound changes |
| Speaker | Chime Test | Audible output |
| Audio Processing | VAD Test | Speech start and end detection |
| Network | Connection Test | Successful Wi-Fi connection |
| AI | Conversation Test | Valid AI response |