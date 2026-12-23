// The launcher replaces this literal with an absolute path beside last-event.
const target = 'claudegotchi-usage.json';

export function register(on) {
  on('session.measure', async ($, event, next) => {
    try {
      const limits = {};
      for (const {kind, percentUsed, resetsAt} of event.rateLimits || []) {
        if (kind !== 'five_hour' && kind !== 'seven_day') continue;
        if (!Number.isFinite(percentUsed) || percentUsed < 0 || percentUsed > 100) continue;
        const reset = resetsAt == null ? null : Date.parse(resetsAt);
        if (reset !== null && !Number.isFinite(reset)) continue;
        limits[kind] = {percent: percentUsed, reset: reset === null ? null : reset / 1000};
      }
      // An empty measurement says nothing new. Keep the last reading until it resets.
      if (Object.keys(limits).length) await $.fs.write(target, JSON.stringify(limits));
    } catch {
      // Usage is optional. A failed write must never interrupt a turn.
    }
    return next(event);
  });
}
