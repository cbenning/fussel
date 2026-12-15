// Small wrappers around browser APIs that can fail or outlive a component.

// Tracks timers and animation frames so a component can cancel them all when it unmounts.
export class Scheduler {
  timers = new Set();
  frames = new Set();

  timeout(fn, ms) {
    const id = setTimeout(() => {
      this.timers.delete(id);
      fn();
    }, ms);
    this.timers.add(id);
    return id;
  }

  frame(fn) {
    const id = requestAnimationFrame(() => {
      this.frames.delete(id);
      fn();
    });
    this.frames.add(id);
    return id;
  }

  // Cancel one timeout or frame; an id that is missing or already done is ignored
  cancelTimeout(id) {
    clearTimeout(id);
    this.timers.delete(id);
  }

  cancelFrame(id) {
    cancelAnimationFrame(id);
    this.frames.delete(id);
  }

  cancelAll() {
    this.timers.forEach((id) => {
      clearTimeout(id);
    });
    this.frames.forEach((id) => {
      cancelAnimationFrame(id);
    });
    this.timers.clear();
    this.frames.clear();
  }
}

// localStorage throws when storage is blocked (some privacy settings and embedded views),
// so settings are best effort: reads fall back to null and failed writes are ignored.
export function readSetting(key) {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

export function saveSetting(key, value) {
  try {
    localStorage.setItem(key, value);
  } catch {
    // Not saved; the setting still applies until the page is reloaded
  }
}
