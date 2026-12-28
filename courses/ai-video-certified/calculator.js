/* The sums behind calculator.html. No prices here: they live in prices.json. */
(function (root) {
  const CHARS_PER_WORD = 6;                       // English, with the space after each word

  /* job:  seconds and pictures and words per film, clip length, tries per shot, films a month
     tool: one entry from prices.json. Returns the cost of a month, and what it takes. */
  function estimate(job, tool) {
    const b = tool.billing, clipLength = Math.min(job.clip, tool.maxClip || job.clip);
    const clips = Math.ceil(Math.ceil(job.seconds / clipLength) * job.tries) * job.films;
    const runs = { video: clips, image: Math.ceil(job.images * job.tries) * job.films, voice: job.films }[tool.kind];
    const units = { video: clips * clipLength, image: runs, voice: job.words * CHARS_PER_WORD * job.films }[tool.kind];
    const out = { clips: runs, units, cost: 0 };
    if (b.type === 'metered') out.cost = units / (tool.kind === 'voice' ? 1000 : 1) * b.price + (b.perClip || 0) * runs;
    else if (b.type === 'plan') { out.credits = units * b.perUnit; out.months = Math.ceil(out.credits / b.credits); out.cost = out.months * b.price; }
    else if (b.type === 'free') out.days = b.perDay ? Math.ceil(runs / b.perDay) : 0;
    else throw new Error('Unknown billing type: ' + b.type);
    return out;
  }
  root.estimate = estimate;
  if (typeof module !== 'undefined') module.exports = { estimate };
})(typeof window === 'undefined' ? {} : window);
