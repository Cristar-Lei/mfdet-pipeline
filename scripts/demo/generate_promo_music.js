#!/usr/bin/env node
/**
 * Generate an original, royalty-free synth soundtrack for the MFDet promo video.
 * No external dependencies. Output is 48 kHz, 16-bit stereo WAV.
 */

'use strict'

const fs = require('fs')
const path = require('path')

const SAMPLE_RATE = 48000
const BPM = 120
const BEAT = 60 / BPM
const BAR = BEAT * 4
const CHORD_SECONDS = BAR * 2
const INTRO_SECONDS = 4
const MAIN_SECONDS = 156.266667
const OUTRO_SECONDS = 5
const OUTRO_START = INTRO_SECONDS + MAIN_SECONDS
const DURATION = OUTRO_START + OUTRO_SECONDS
const FRAME_COUNT = Math.ceil(DURATION * SAMPLE_RATE)

const left = new Float32Array(FRAME_COUNT)
const right = new Float32Array(FRAME_COUNT)

const CHORDS = [
  { bass: 38, notes: [50, 57, 62, 65, 69] }, // D minor
  { bass: 34, notes: [46, 53, 58, 62, 65] }, // Bb major
  { bass: 41, notes: [41, 48, 53, 57, 60] }, // F major
  { bass: 36, notes: [48, 55, 60, 64, 67] }, // C major
]

function midiToHz(note) {
  return 440 * Math.pow(2, (note - 69) / 12)
}

function panGains(pan) {
  const clamped = Math.max(-1, Math.min(1, pan))
  const angle = (clamped + 1) * Math.PI / 4
  return [Math.cos(angle), Math.sin(angle)]
}

function addSample(index, l, r) {
  if (index < 0 || index >= FRAME_COUNT) return
  left[index] += l
  right[index] += r
}

function mulberry32(seed) {
  let value = seed >>> 0
  return function next() {
    value += 0x6d2b79f5
    let t = value
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

function addPadChord(start, duration, chord, amplitude, releaseSeconds) {
  const attack = 0.75
  const total = duration + releaseSeconds
  const panValues = [-0.45, 0.32, -0.16, 0.48, 0.08]
  const startIndex = Math.floor(start * SAMPLE_RATE)
  const count = Math.floor(total * SAMPLE_RATE)

  chord.notes.forEach((note, noteIndex) => {
    const frequency = midiToHz(note)
    const detunedFrequency = frequency * (noteIndex % 2 === 0 ? 1.003 : 0.997)
    const [panLeft, panRight] = panGains(panValues[noteIndex] || 0)
    const noteAmplitude = amplitude * (noteIndex === 0 ? 1.05 : 0.9)

    for (let i = 0; i < count; i++) {
      const t = i / SAMPLE_RATE
      let envelope = 1
      if (t < attack) {
        envelope = 0.5 - 0.5 * Math.cos(Math.PI * t / attack)
      }
      const remaining = total - t
      if (remaining < releaseSeconds) {
        envelope *= 0.5 - 0.5 * Math.cos(
          Math.PI * Math.max(0, remaining) / releaseSeconds,
        )
      }
      const phaseA = 2 * Math.PI * frequency * t
      const phaseB = 2 * Math.PI * detunedFrequency * t
      const wave = (
        Math.sin(phaseA) * 0.50
        + Math.sin(phaseB) * 0.30
        + Math.sin(phaseA * 2) * 0.14
        + Math.sin(phaseA * 3) * 0.05
      ) * envelope * noteAmplitude
      addSample(startIndex + i, wave * panLeft, wave * panRight)
    }
  })
}

function addBass(start, duration, frequency, amplitude) {
  const [panLeft, panRight] = panGains(0)
  const startIndex = Math.floor(start * SAMPLE_RATE)
  const count = Math.floor(duration * SAMPLE_RATE)

  for (let i = 0; i < count; i++) {
    const t = i / SAMPLE_RATE
    let envelope = (1 - Math.exp(-t * 190)) * Math.exp(-t * 2.7)
    const remaining = duration - t
    if (remaining < 0.065) {
      envelope *= Math.max(0, remaining) / 0.065
    }
    const phase = 2 * Math.PI * frequency * t
    const wave = (
      Math.sin(phase)
      + Math.sin(phase * 2) * 0.20
      + Math.sin(phase * 3) * 0.06
    ) * envelope * amplitude
    addSample(startIndex + i, wave * panLeft, wave * panRight)
  }
}

function addKick(start, amplitude) {
  const duration = 0.33
  const startIndex = Math.floor(start * SAMPLE_RATE)
  const count = Math.floor(duration * SAMPLE_RATE)
  let phase = 0

  for (let i = 0; i < count; i++) {
    const t = i / SAMPLE_RATE
    const frequency = 43 + 72 * Math.exp(-t * 30)
    phase += 2 * Math.PI * frequency / SAMPLE_RATE
    const envelope = Math.exp(-t * 13)
    const click = Math.sin(2 * Math.PI * 135 * t) * Math.exp(-t * 240) * 0.12
    const wave = (Math.sin(phase) + Math.sin(phase * 2) * 0.14) * envelope * amplitude + click * amplitude
    addSample(startIndex + i, wave, wave)
  }
}

function addSnare(start, amplitude, seed) {
  const duration = 0.22
  const startIndex = Math.floor(start * SAMPLE_RATE)
  const count = Math.floor(duration * SAMPLE_RATE)
  const random = mulberry32(seed)
  let previousNoise = 0
  let highPass = 0
  let lowPass = 0

  for (let i = 0; i < count; i++) {
    const t = i / SAMPLE_RATE
    const noise = random() * 2 - 1
    highPass = 0.88 * (highPass + noise - previousNoise)
    previousNoise = noise
    lowPass += 0.34 * (highPass - lowPass)
    const noiseEnvelope = Math.exp(-t * 23)
    const body = Math.sin(2 * Math.PI * 188 * t) * Math.exp(-t * 34) * 0.30
    const wave = (lowPass * noiseEnvelope * 0.54 + body) * amplitude
    addSample(startIndex + i, wave, wave)
  }
}

function addHat(start, amplitude, open, seed) {
  const duration = open ? 0.16 : 0.048
  const startIndex = Math.floor(start * SAMPLE_RATE)
  const count = Math.floor(duration * SAMPLE_RATE)
  const random = mulberry32(seed)
  const [panLeft, panRight] = panGains(seed % 2 === 0 ? -0.28 : 0.28)
  let previousNoise = 0
  let previousHighPass = 0
  let highPassA = 0
  let highPassB = 0

  for (let i = 0; i < count; i++) {
    const t = i / SAMPLE_RATE
    const noise = random() * 2 - 1
    highPassA = 0.62 * (highPassA + noise - previousNoise)
    previousNoise = noise
    highPassB = 0.62 * (highPassB + highPassA - previousHighPass)
    previousHighPass = highPassA
    const envelope = Math.exp(-t * (open ? 17 : 78))
    const wave = highPassB * envelope * amplitude
    addSample(startIndex + i, wave * panLeft, wave * panRight)
  }
}

function addPluck(start, frequency, amplitude, pan, duration = 0.52) {
  const startIndex = Math.floor(start * SAMPLE_RATE)
  const count = Math.floor(duration * SAMPLE_RATE)
  const [panLeft, panRight] = panGains(pan)

  for (let i = 0; i < count; i++) {
    const t = i / SAMPLE_RATE
    const envelope = (1 - Math.exp(-t * 440)) * Math.exp(-t * 8.4)
    const phase = 2 * Math.PI * frequency * t
    const wave = (
      Math.sin(phase)
      + Math.sin(phase * 2) * 0.20
      + Math.sin(phase * 3) * 0.06
    ) * envelope * amplitude
    addSample(startIndex + i, wave * panLeft, wave * panRight)
  }
}

function addSwell(start, duration, amplitude, seed) {
  const startIndex = Math.floor(start * SAMPLE_RATE)
  const count = Math.floor(duration * SAMPLE_RATE)
  const randomLeft = mulberry32(seed)
  const randomRight = mulberry32(seed + 17)
  let previousLeft = 0
  let previousRight = 0
  let highLeft = 0
  let highRight = 0

  for (let i = 0; i < count; i++) {
    const t = i / SAMPLE_RATE
    const progress = t / duration
    const envelope = progress * progress * Math.exp(-Math.max(0, t - duration + 0.12) * 35)
    const noiseLeft = randomLeft() * 2 - 1
    const noiseRight = randomRight() * 2 - 1
    highLeft = 0.96 * (highLeft + noiseLeft - previousLeft)
    highRight = 0.96 * (highRight + noiseRight - previousRight)
    previousLeft = noiseLeft
    previousRight = noiseRight
    addSample(
      startIndex + i,
      highLeft * envelope * amplitude,
      highRight * envelope * amplitude,
    )
  }
}

function chordAt(time) {
  const index = Math.floor(time / CHORD_SECONDS) % CHORDS.length
  return CHORDS[(index + CHORDS.length) % CHORDS.length]
}

// Warm analog-style pad bed.
for (let time = 0; time < 160; time += CHORD_SECONDS) {
  const chord = chordAt(time)
  let gain = 0.034
  if (time < INTRO_SECONDS) gain = 0.038
  if (time >= 76 && time < 84) gain = 0.040
  if (time >= 128) gain = 0.036
  addPadChord(time, CHORD_SECONDS, chord, gain, 0.9)
}
addPadChord(160, Math.max(1, DURATION - 160), CHORDS[0], 0.045, 1.9)

// Bass pulse and offbeat octave lift.
for (let index = 0; ; index++) {
  const time = INTRO_SECONDS + index * BEAT
  if (time >= 160) break
  const chord = chordAt(time)
  const root = midiToHz(chord.bass)
  let gain = 1
  if (time < 12) gain = 0.68
  if (time >= 76 && time < 84) gain = 0.58
  if (time >= 128) gain = 1.08
  addBass(time, 0.41, root, 0.145 * gain)
  addBass(time + BEAT * 0.5, 0.18, root * 2, 0.052 * gain)
}

// Four-on-floor drums with an intro build and a short breakdown.
for (let index = 0; ; index++) {
  const time = INTRO_SECONDS + index * BEAT
  if (time >= 160) break
  const barBeat = index % 4
  let kickGain = 0.76
  if (time < 12) {
    if (barBeat % 2 !== 0) continue
    kickGain = 0.50
  } else if (time >= 76 && time < 84) {
    if (barBeat !== 0) continue
    kickGain = 0.48
  } else if (time >= 128) {
    kickGain = 0.90
  }
  addKick(time, 0.43 * kickGain)

  if (time >= 20 && time < 160 && !(time >= 76 && time < 84) && (barBeat === 1 || barBeat === 3)) {
    addSnare(time, time >= 128 ? 0.086 : 0.072, 5000 + index)
  }
}

// Closed and open hats on a sixteenth-note grid.
for (let index = Math.ceil(8 / 0.125); ; index++) {
  const time = index * 0.125
  if (time >= 160) break
  const step = index % 4
  let hatGain = 0.013
  let open = false
  if (step === 2) {
    hatGain = 0.032
    open = true
  } else if (step === 1) {
    hatGain = 0.020
  } else if (step === 3) {
    hatGain = 0.022
  }
  if (time >= 76 && time < 84) hatGain *= 0.62
  addHat(time, hatGain, open, 9000 + index)
}

// Syncopated pluck arpeggio with stereo echoes.
const arpPattern = [0, 2, 1, 3, 2, 4, 1, 3, 0, 2, 1, 4, 2, 3, 1, 2]
const arpAccent = [1.0, 0.38, 0.68, 0.36, 0.84, 0.44, 0.62, 0.34, 0.94, 0.40, 0.70, 0.46, 0.86, 0.40, 0.64, 0.42]
const sixteenth = BEAT / 4

for (let index = 0; ; index++) {
  const time = index * sixteenth
  if (time >= 160) break
  const chord = chordAt(time)
  const step = index % 16
  const note = chord.notes[arpPattern[step]] + 12
  let gain = 0.062
  if (time < INTRO_SECONDS) gain = 0.040
  else if (time >= 20) gain = 0.068
  if (time >= 76 && time < 84) gain *= 0.78
  if (time >= 128) gain *= 1.08

  const frequency = midiToHz(note)
  const pan = step % 2 === 0 ? -0.28 : 0.28
  const amplitude = gain * arpAccent[step]
  addPluck(time, frequency, amplitude, pan)
  addPluck(time + BEAT * 0.75, frequency, amplitude * 0.26, -pan)
  addPluck(time + BEAT * 1.5, frequency, amplitude * 0.10, pan * 0.6)

  if (time >= 84 && step % 4 === 0) {
    addPluck(time, midiToHz(note + 12), amplitude * 0.22, -pan * 0.7, 0.38)
  }
}

// Soft transitions into the main demo, breakdown, and outro.
addSwell(2.9, 1.1, 0.013, 3101)
addSwell(74.8, 1.2, 0.009, 4107)
addSwell(158.8, 1.2, 0.015, 5109)

// Gentle master saturation, peak normalization, and final fade-out.
for (let i = 0; i < FRAME_COUNT; i++) {
  left[i] = Math.tanh(left[i] * 1.08)
  right[i] = Math.tanh(right[i] * 1.08)
}

let peak = 0
for (let i = 0; i < FRAME_COUNT; i++) {
  peak = Math.max(peak, Math.abs(left[i]), Math.abs(right[i]))
}
const normalization = peak > 0 ? 0.86 / peak : 1
const fadeOutSeconds = 2.4
const fadeOutStart = DURATION - fadeOutSeconds

for (let i = 0; i < FRAME_COUNT; i++) {
  const time = i / SAMPLE_RATE
  let fade = 1
  if (time > fadeOutStart) {
    const progress = Math.min(1, (time - fadeOutStart) / fadeOutSeconds)
    fade = 0.5 + 0.5 * Math.cos(Math.PI * progress)
  }
  left[i] *= normalization * fade
  right[i] *= normalization * fade
}

const outputPath = process.argv[2]
  ? path.resolve(process.argv[2])
  : path.resolve(__dirname, '..', '..', '.mfdet', 'cache', 'promo', 'mfdet-promo-music.wav')

fs.mkdirSync(path.dirname(outputPath), { recursive: true })

const dataBytes = FRAME_COUNT * 2 * 2
const wav = Buffer.alloc(44 + dataBytes)
wav.write('RIFF', 0)
wav.writeUInt32LE(36 + dataBytes, 4)
wav.write('WAVE', 8)
wav.write('fmt ', 12)
wav.writeUInt32LE(16, 16)
wav.writeUInt16LE(1, 20)
wav.writeUInt16LE(2, 22)
wav.writeUInt32LE(SAMPLE_RATE, 24)
wav.writeUInt32LE(SAMPLE_RATE * 2 * 2, 28)
wav.writeUInt16LE(2 * 2, 32)
wav.writeUInt16LE(16, 34)
wav.write('data', 36)
wav.writeUInt32LE(dataBytes, 40)

let offset = 44
for (let i = 0; i < FRAME_COUNT; i++) {
  const l = Math.max(-1, Math.min(1, left[i]))
  const r = Math.max(-1, Math.min(1, right[i]))
  wav.writeInt16LE(Math.round(l * 32767), offset)
  wav.writeInt16LE(Math.round(r * 32767), offset + 2)
  offset += 4
}

fs.writeFileSync(outputPath, wav)
console.log(JSON.stringify({
  output: outputPath,
  duration: Number(DURATION.toFixed(3)),
  sampleRate: SAMPLE_RATE,
  channels: 2,
  bytes: wav.length,
}, null, 2))
