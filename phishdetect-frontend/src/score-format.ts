/** Keep a rounded score distinguishable from the URL decision threshold. */
export function scoreNearThreshold(score: number, threshold: number) {
  return score !== threshold && score.toFixed(4) === threshold.toFixed(4);
}

export function decisionScore(score: number, threshold: number) {
  if (!scoreNearThreshold(score, threshold)) return score.toFixed(4);
  for (let digits = 5; digits <= 15; digits++) {
    if (score.toFixed(digits) !== threshold.toFixed(digits)) return score.toFixed(digits);
  }
  return String(score);
}
