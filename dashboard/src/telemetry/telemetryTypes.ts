export type TelemetrySource = 'SIM' | 'ESP32' | 'REPLAY';

export type EnginePhase =
  | 'STOPPED'
  | 'CRANKING'
  | 'TURNING'
  | 'IDLE'
  | 'RUNNING'
  | 'WOT'
  | 'E-STOP';

export type TemperatureFault =
  | 'NOMINAL'
  | 'WARN_HIGH'
  | 'OVERHEAT'
  | 'OPEN_PROBE'
  | 'NO_READING'
  | 'CHECKING'
  | 'UNSTABLE'
  | 'INVALID_READING'
  | 'RAW_ONLY'
  | 'REVERSED_POLARITY';

export type GpsFixMode = 'NO_FIX' | '2D_FIX' | '3D_FIX' | 'RTK_FIX';

export type ButtonState = 'up' | 'DOWN';

export type ThrottleAuthority = 'HW_KNOB' | 'SW_OVERRIDE';

export type FuelState = 'OFF' | 'NO_READING' | 'UNCALIBRATED' | 'OK';

export type FuelFlowSensorState = 'OFF' | 'UNCALIBRATED' | 'OK';

export interface GpsTelemetry {
  fix: GpsFixMode;
  satellites: number;
  hdop: number;
  latitude: number;
  longitude: number;
  altitudeMeters: number;
  headingDegrees: number;
}

export interface InterlockTelemetry {
  edgeLinkOnline: boolean;
  knobAtIdle: boolean;
  armed: boolean;
  ignitionOn: boolean;
  starterCranking: boolean;
  estopLatched: boolean;
  buttonACdi: ButtonState;
  buttonBStarter: ButtonState;
}

export type StandLink = 'OK' | 'EDGE_SILENT' | 'BOARD_SILENT' | 'BOARD_UNPLUGGED' | 'PANEL_STOPPED';

export interface SessionRecordingStatus {
  sessionId: string | null;
  recording: boolean;
  enabled: boolean;
  durationSeconds: number;
  samples: number;
}

export interface SessionSummary {
  id: string;
  started_at_ms: number | null;
  updated_at_ms: number | null;
  duration_s: number;
  samples: number;
  peak_rpm: number;
  max_temp_c: number | null;
  max_raw_temp_c?: number | null;
  max_flow_ml_min: number;
  fuel_used_ml: number;
  active?: boolean;
}

export interface StandStatus {
  link: StandLink;
  edgeHeard: boolean;
  physicalControlsOn: boolean;
  rockerAtOn: boolean;
  ignitionWanted: boolean;
  starterButtonDown: boolean;
  knobStatus: 'none' | 'idle' | 'open';
  knobMv: number;
  knobArmed: boolean;
  outputsEnabled: boolean;
  rpmProtectionOn: boolean;
  rpmPulses: number;
  throttleLatched: boolean;
  starterLocked: boolean;
  notice: string | null;
  session: SessionRecordingStatus | null;
}
export interface TelemetrySnapshot {
  timestampMs: number;
  source: TelemetrySource;
  stand: StandStatus | null;
  heartbeatMs: number;
  enginePhase: EnginePhase;
  runTimeSeconds: number;
  speedKmh: number | null;
  speedKnots: number | null;
  rpm: number;
  rawRpm: number;
  hallRpm: number;
  peakRpm: number;
  temperatureC: number | null;
  rawTemperatureC?: number | null;
  temperatureTrendCPerSec: number;
  temperatureFault: TemperatureFault;
  throttlePercent: number;
  throttleUs: number;
  knobUs: number;
  knobIdleUs: number;
  throttleMaxUs: number;
  throttleAuthority: ThrottleAuthority;
  cdiVolts: number | null;
  cdiVoltsOverRange: boolean;
  cdiVoltsLowest10s: number | null;
  servoVolts: number | null;
  servoVoltsOverRange: boolean;
  servoVoltsLowest10s: number | null;
  fuelPercent: number | null;
  fuelGrams: number | null;
  fuelState: FuelState;
  fuelFlowLitresPerHour: number | null;
  fuelFlowGramsPerMinute: number | null;
  fuelFlowSensorState: FuelFlowSensorState;
  fuelFlowSensorMlPerMin: number | null;
  fuelUsedMillilitres: number | null;
  windSpeedKmh: number | null;
  windDirectionDegrees: number | null;
  gps: GpsTelemetry | null;
  interlocks: InterlockTelemetry;
}

export interface TelemetryHistoryPoint {
  timeLabel: string;
  timestampMs: number;
  rpm: number;
  speedKmh: number | null;
  temperatureC: number | null;
  rawTemperatureC: number | null;
  throttlePercent: number;
  fuelPercent: number | null;
  flowMlPerMin: number | null;
  fuelUsedMl: number | null;
  windSpeedKmh: number | null;
}

export type TelemetryCommand =
  | { type: 'ESTOP' }
  | { type: 'CLEAR_ESTOP' }
  | { type: 'RESET_STAND' }
  | { type: 'SET_RECORDING'; on: boolean }
  | { type: 'ENABLE_INPUTS' }
  | { type: 'SET_ARMED'; armed: boolean }
  | { type: 'SET_IGNITION'; on: boolean }
  | { type: 'SET_STARTER'; active: boolean }
  | { type: 'SET_THROTTLE_AUTHORITY'; authority: ThrottleAuthority }
  | { type: 'SET_THROTTLE_US'; microseconds: number }
  | { type: 'SET_SIM_KNOB_US'; microseconds: number }
  | { type: 'RESET_PEAK_RPM' }
  | { type: 'ENABLE_OUTPUTS' }
  | { type: 'RAW_SERIAL'; line: string };
export interface CommandAck {
  accepted: boolean;
  reason: string;
}

export interface EspTelemetryTransport {
  readonly source: TelemetrySource;
  start(onSnapshot: (snapshot: TelemetrySnapshot) => void): void;
  stop(): void;
  sendCommand(command: TelemetryCommand): CommandAck;
}

export interface TelemetryThresholds {
  rpmRedline: number;
  rpmMaxScale: number;
  speedMaxKmh: number;
  tempWarnC: number;
  tempCritC: number;
  tempMaxScaleC: number;
  fuelLowPercent: number;
  fuelCritPercent: number;
  windWarnKmh: number;
  windHighKmh: number;
  windMaxScaleKmh: number;
  watchdogLimitMs: number;
}

export const DEFAULT_THRESHOLDS: TelemetryThresholds = {
  rpmRedline: 8000,
  rpmMaxScale: 10000,
  speedMaxKmh: 160,
  tempWarnC: 185,
  tempCritC: 210,
  tempMaxScaleC: 240,
  fuelLowPercent: 25,
  fuelCritPercent: 12,
  windWarnKmh: 35,
  windHighKmh: 55,
  windMaxScaleKmh: 70,
  watchdogLimitMs: 1500,
};

export const INITIAL_TELEMETRY_SNAPSHOT: TelemetrySnapshot = {
  timestampMs: Date.now(),
  source: 'SIM',
  stand: null,
  heartbeatMs: 20,
  enginePhase: 'STOPPED',
  runTimeSeconds: 0,
  speedKmh: 0,
  speedKnots: 0,
  rpm: 0,
  rawRpm: 0,
  hallRpm: 0,
  peakRpm: 0,
  temperatureC: 28.4,
  temperatureTrendCPerSec: 0,
  temperatureFault: 'NOMINAL',
  throttlePercent: 0,
  throttleUs: 1050,
  knobUs: 1050,
  knobIdleUs: 1050,
  throttleMaxUs: 1950,
  throttleAuthority: 'HW_KNOB',
  cdiVolts: 12.6,
  cdiVoltsOverRange: false,
  cdiVoltsLowest10s: 12.4,
  servoVolts: 5.05,
  servoVoltsOverRange: false,
  servoVoltsLowest10s: 4.98,
  fuelPercent: 86,
  fuelGrams: 2580,
  fuelState: 'OK',
  fuelFlowLitresPerHour: 0,
  fuelFlowGramsPerMinute: 0,
  fuelFlowSensorState: 'OK',
  fuelFlowSensorMlPerMin: 0,
  fuelUsedMillilitres: 0,
  windSpeedKmh: 12.4,
  windDirectionDegrees: 315,
  gps: {
    fix: '3D_FIX',
    satellites: 14,
    hdop: 0.72,
    latitude: -6.208763,
    longitude: 106.845599,
    altitudeMeters: 42.5,
    headingDegrees: 48,
  },
  interlocks: {
    edgeLinkOnline: true,
    knobAtIdle: true,
    armed: false,
    ignitionOn: false,
    starterCranking: false,
    estopLatched: false,
    buttonACdi: 'up',
    buttonBStarter: 'up',
  },
};
