import { Scheduler } from './browser';

describe('Scheduler', () => {
  beforeEach(() =>
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'requestAnimationFrame', 'cancelAnimationFrame'] })
  );
  afterEach(() => vi.useRealTimers());

  it('runs a timeout and a frame, then forgets them', () => {
    const scheduler = new Scheduler();
    const calls = [];
    scheduler.timeout(() => calls.push('timeout'), 100);
    scheduler.frame(() => calls.push('frame'));
    expect(vi.getTimerCount()).toBe(2);
    vi.advanceTimersByTime(100);
    expect(calls).toEqual(['frame', 'timeout']);
    expect(scheduler.timers.size + scheduler.frames.size).toBe(0);
  });

  it('cancels one timeout or frame and leaves the others', () => {
    const scheduler = new Scheduler();
    const calls = [];
    const timeout = scheduler.timeout(() => calls.push('cancelled timeout'), 100);
    const frame = scheduler.frame(() => calls.push('cancelled frame'));
    scheduler.timeout(() => calls.push('kept timeout'), 100);
    scheduler.cancelTimeout(timeout);
    scheduler.cancelFrame(frame);
    vi.advanceTimersByTime(100);
    expect(calls).toEqual(['kept timeout']);
  });

  it('ignores an id that is missing or already done', () => {
    const scheduler = new Scheduler();
    const id = scheduler.timeout(() => {}, 10);
    vi.advanceTimersByTime(10);
    expect(() => {
      scheduler.cancelTimeout(id);
      scheduler.cancelTimeout(undefined);
      scheduler.cancelFrame(null);
    }).not.toThrow();
  });

  it('cancels everything that is pending', () => {
    const scheduler = new Scheduler();
    const fn = vi.fn();
    scheduler.timeout(fn, 100);
    scheduler.frame(fn);
    scheduler.cancelAll();
    vi.advanceTimersByTime(1000);
    expect(fn).not.toHaveBeenCalled();
    expect(vi.getTimerCount()).toBe(0);
  });
});
