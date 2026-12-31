import type { MlBaselineResult, OhlcvBar } from '../../src/types/stockpilot.ts';
import { computeRsi, computeSma } from './technicalMath.ts';

function sigmoid(z: number): number {
  if (z > 35) return 1;
  if (z < -35) return 0;
  return 1 / (1 + Math.exp(-z));
}

/**
 * Reproducible, time-ordered walk-forward logistic classifier experiment.
 * Predicts whether the next trading day's close is higher than today's close
 * using strictly lagged features (no future leakage).
 */
export function runWalkForwardMlBaseline(bars: OhlcvBar[]): MlBaselineResult {
  const nonPredictiveNotice =
    'Educational statistical baseline only: out-of-sample directional accuracy near historical base rates does not imply tradable forecasting power or future price predictability.';
  const featureNames = [
    '1-Day Lagged Return',
    '5-Day Lagged Return',
    '10-Day Lagged Return',
    '10-Day Rolling Volatility',
    'RSI (14) Centered',
    'Close / SMA(20) Deviation',
  ];

  if (bars.length < 60) {
    return {
      status: 'unavailable',
      reason: `Requires at least 60 trading sessions for a time-ordered train/test split (received ${bars.length}).`,
      modelName: 'L2-Regularized Logistic Classifier (Time-Ordered 70/30 Split)',
      targetDefinition: 'Next-session close > current-session close (binary)',
      trainSamples: 0,
      testSamples: 0,
      accuracy: null,
      baselineUpRate: null,
      precision: null,
      recall: null,
      featureNames,
      limitations: [
        'Insufficient historical observations for statistical evaluation.',
      ],
      nonPredictiveNotice,
    };
  }

  const closes = bars.map((b) => b.close);
  const rsi14 = computeRsi(closes, 14);
  const sma20 = computeSma(closes, 20);

  const samples: Array<{ x: number[]; y: number }> = [];
  for (let i = 20; i < closes.length - 1; i += 1) {
    const r1 = (closes[i] - closes[i - 1]) / closes[i - 1];
    const r5 = (closes[i] - closes[i - 5]) / closes[i - 5];
    const r10 = (closes[i] - closes[i - 10]) / closes[i - 10];
    const windowRets: number[] = [];
    for (let j = i - 9; j <= i; j += 1) {
      windowRets.push((closes[j] - closes[j - 1]) / closes[j - 1]);
    }
    const meanRet = windowRets.reduce((a, b) => a + b, 0) / windowRets.length;
    const vol10 = Math.sqrt(
      windowRets.reduce((a, b) => a + (b - meanRet) ** 2, 0) / Math.max(1, windowRets.length - 1),
    );
    const rsiVal = rsi14[i] ?? 50;
    const smaVal = sma20[i] ?? closes[i];
    const smaDev = (closes[i] - smaVal) / smaVal;

    const target = closes[i + 1] > closes[i] ? 1 : 0;
    samples.push({
      x: [r1, r5, r10, vol10, (rsiVal - 50) / 50, smaDev],
      y: target,
    });
  }

  const splitIdx = Math.floor(samples.length * 0.7);
  const train = samples.slice(0, splitIdx);
  const test = samples.slice(splitIdx);

  if (train.length < 20 || test.length < 10) {
    return {
      status: 'unavailable',
      reason: 'Insufficient post-warmup samples for train/test evaluation.',
      modelName: 'L2-Regularized Logistic Classifier (Time-Ordered 70/30 Split)',
      targetDefinition: 'Next-session close > current-session close (binary)',
      trainSamples: train.length,
      testSamples: test.length,
      accuracy: null,
      baselineUpRate: null,
      precision: null,
      recall: null,
      featureNames,
      limitations: ['Too few test samples after feature warm-up.'],
      nonPredictiveNotice,
    };
  }

  // Standardize using ONLY training mean/std (leakage prevention)
  const numFeatures = featureNames.length;
  const means = new Array(numFeatures).fill(0);
  const stds = new Array(numFeatures).fill(1);

  for (let f = 0; f < numFeatures; f += 1) {
    means[f] = train.reduce((sum, s) => sum + s.x[f], 0) / train.length;
    const variance =
      train.reduce((sum, s) => sum + (s.x[f] - means[f]) ** 2, 0) / Math.max(1, train.length - 1);
    stds[f] = Math.max(1e-6, Math.sqrt(variance));
  }

  const normalize = (x: number[]): number[] => x.map((v, f) => (v - means[f]) / stds[f]);

  // Deterministic batch gradient descent with L2 regularization
  const weights = new Array(numFeatures).fill(0);
  let bias = 0;
  const lr = 0.08;
  const l2 = 0.05;
  const epochs = 220;

  for (let epoch = 0; epoch < epochs; epoch += 1) {
    const gradW = new Array(numFeatures).fill(0);
    let gradB = 0;
    for (const s of train) {
      const xn = normalize(s.x);
      let z = bias;
      for (let f = 0; f < numFeatures; f += 1) z += weights[f] * xn[f];
      const pred = sigmoid(z);
      const err = pred - s.y;
      gradB += err;
      for (let f = 0; f < numFeatures; f += 1) {
        gradW[f] += err * xn[f];
      }
    }
    bias -= (lr * gradB) / train.length;
    for (let f = 0; f < numFeatures; f += 1) {
      weights[f] -= lr * (gradW[f] / train.length + l2 * weights[f]);
    }
  }

  // Evaluate out-of-sample on chronological test window
  let tp = 0;
  let fp = 0;
  let fn = 0;
  let correct = 0;
  let testUps = 0;

  for (const s of test) {
    if (s.y === 1) testUps += 1;
    const xn = normalize(s.x);
    let z = bias;
    for (let f = 0; f < numFeatures; f += 1) z += weights[f] * xn[f];
    const predLabel = sigmoid(z) >= 0.5 ? 1 : 0;
    if (predLabel === s.y) correct += 1;
    if (predLabel === 1 && s.y === 1) tp += 1;
    if (predLabel === 1 && s.y === 0) fp += 1;
    if (predLabel === 0 && s.y === 1) fn += 1;
  }

  const accuracy = Number(((correct / test.length) * 100).toFixed(1));
  const baselineUpRate = Number(((Math.max(testUps, test.length - testUps) / test.length) * 100).toFixed(1));
  const precision = tp + fp > 0 ? Number(((tp / (tp + fp)) * 100).toFixed(1)) : 0;
  const recall = tp + fn > 0 ? Number(((tp / (tp + fn)) * 100).toFixed(1)) : 0;

  return {
    status: 'executed',
    modelName: 'L2-Regularized Logistic Classifier (Time-Ordered 70/30 Split)',
    targetDefinition: 'Next-session close > current-session close (binary)',
    trainSamples: train.length,
    testSamples: test.length,
    accuracy,
    baselineUpRate,
    precision,
    recall,
    featureNames,
    limitations: [
      'Uses price-and-volume-derived technical lags only; omits macro, earnings surprises, and order-book liquidity.',
      'Daily equity returns exhibit low signal-to-noise ratio and non-stationarity across market regimes.',
      'Does not account for transaction costs, slippage, or execution timing.',
    ],
    nonPredictiveNotice,
  };
}
