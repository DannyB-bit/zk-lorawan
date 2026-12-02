#![cfg(all(target_os = "linux", feature = "os-poll", feature = "os-ext"))]
//! Regression test for tokio-rs/mio#1948 (FRONTIER-GH-0060 repaired target).
//!
//! At base 844cf258069e, `Selector::select` computes the epoll_wait timeout as
//! `Duration::as_millis() as libc::c_int` with no clamp. A timeout of 2^32 ms
//! truncates to 0, so epoll_wait returns immediately instead of blocking.
//! This test fails on the unpatched base and passes once the conversion is
//! clamped to c_int::MAX.

use mio::{Events, Poll, Token, Waker};
use std::sync::Arc;
use std::thread;
use std::time::{Duration, Instant};

#[test]
fn huge_epoll_timeout_does_not_truncate_to_zero() {
    let huge = Duration::from_millis(1u64 << 32); // 2^32 ms: truncates to 0 as c_int
    let mut poll = Poll::new().expect("Poll::new");
    // The Waker must stay alive until after poll returns: dropping it closes
    // the backing eventfd and the pending wakeup is lost.
    let waker = Arc::new(Waker::new(poll.registry(), Token(0)).expect("Waker::new"));
    let thread_waker = waker.clone();
    let waker_thread = thread::spawn(move || {
        thread::sleep(Duration::from_millis(300));
        thread_waker.wake().expect("wake");
    });

    let mut events = Events::with_capacity(8);
    let start = Instant::now();
    poll.poll(&mut events, Some(huge)).expect("poll");
    let elapsed = start.elapsed();
    waker_thread.join().unwrap();

    assert!(
        elapsed >= Duration::from_millis(250),
        "epoll_wait returned after {:?}, before the 300ms waker: the huge timeout was \
         truncated by the unchecked u128 -> c_int cast (mio#1948)",
        elapsed
    );
    assert!(
        events.iter().any(|event| event.token() == Token(0)),
        "expected the waker event after blocking on the clamped timeout"
    );
}
