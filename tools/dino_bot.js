// Chrome Dino autopilot — canonical engine-reading bot + realtime fixes.
//
// Paste into the console of https://wayou.github.io/t-rex-runner/
// (any page exposing `Runner.instance_`, including chrome://dino itself if you
// open DevTools manually).
//
// Logic (battle-tested 2026-10-29, runs of 247-320 points):
//   - find the first obstacle AHEAD: horizon.obstacles.find(o => o.xPos > tRex.xPos)
//   - jump when distance <= 80 + speed*9 (JUMP_SPEED 50)
//   - PTERODACTYL: yPos===75 -> duck; yPos===100 -> jump; release duck when passed
//   - watchdog: on crash, count it and r.restart()
//
// The two realtime fixes matter when the tab is NOT focused:
//   1. requestAnimationFrame is paused by the browser when the tab is hidden;
//      aliasing it to setTimeout keeps the game simulating in real time.
//   2. the engine pauses on visibilitychange; the injected-tap-first flow below
//      starts the game only after distanceRan grows, so the engine's own
//      intro/playing state machine stays consistent.
//
// Stop the bot: reload the page.

(async () => {
  const w = window, r = w.Runner.instance_;

  // --- realtime fix 1: RAF -> setTimeout alias --------------------------------
  if (!w.__rafAliased) {
    w.requestAnimationFrame = (cb) => setTimeout(() => cb(performance.now()), 1000 / 60);
    w.cancelAnimationFrame = (id) => clearTimeout(id);
    w.__rafAliased = true;
  }

  // --- start the game with real key taps (engine-own state machine) -----------
  const tap = () => {
    const c = 32;
    document.dispatchEvent(new KeyboardEvent('keydown', { keyCode: c, which: c, code: 'Space', bubbles: true }));
    setTimeout(() => document.dispatchEvent(new KeyboardEvent('keyup', { keyCode: c, which: c, code: 'Space', bubbles: true })), 80);
  };
  let started = false;
  for (let i = 0; i < 4 && !started; i++) {
    tap();
    await new Promise((res) => setTimeout(res, 600));
    started = r.distanceRan > 0 || r.crashed;
  }
  if (!started) { console.warn('game would not start (playing/intro state):', r.playing, r.playingIntro, document.visibilityState); return; }

  // --- the bot -----------------------------------------------------------------
  let score = 0, jumps = 0, ducks = 0, deaths = 0, last = '-', ducking = false;
  const runner = () => {
    try {
      if (r.crashed) { deaths++; last = 'crash@' + score; r.restart(); }
      const t = r.tRex;
      score = Math.round(r.distanceMeter.getActualDistance(r.distanceRan));
      if (!t.jumping) {
        const ob = r.horizon.obstacles.find((o) => o.xPos > t.xPos);
        const dist = ob ? ob.xPos - t.xPos : null;
        const T = 80 + r.currentSpeed * 9;
        if (ob && dist <= T) {
          if (ob.typeConfig.type === 'PTERODACTYL') {
            if (ob.yPos === 75) {
              if (!t.ducking) { t.setDuck(true); ducks++; ducking = true; last = 'bird75-duck@d' + Math.round(dist); }
            } else if (ob.yPos === 100) {
              t.startJump(50); jumps++; last = 'bird100-jump@d' + Math.round(dist);
            }
          } else {
            t.startJump(50); jumps++;
            last = (ob.typeConfig.type || '?') + '@d' + Math.round(dist);
          }
        } else if (ducking && (!ob || ob.xPos - t.xPos < -40)) {
          t.setDuck(false); ducking = false;
        }
      }
    } catch (e) {
      console.warn('dino bot error:', e.message);
    }
    w.requestAnimationFrame(runner);
  };
  runner();

  // live stats in the console
  window.__bot = {
    get score() { return score },
    get jumps() { return jumps },
    get ducks() { return ducks },
    get deaths() { return deaths },
    get last() { return last },
  };
  console.log('dino bot: __bot.score / .jumps / .ducks / .deaths / .last');
})();
