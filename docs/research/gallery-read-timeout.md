# Intermittent screenshot gallery read timeout

On 2026-12-08 the full shared-desktop suite reported `Gallery reads
did not finish` in
`ScreenshotGalleryTests.test_scroll_surface_cache_matches_full_redraw_at_each_resolution`.
The timeout occurred while draining the reads submitted for a scroll.
The isolated 39-test gallery module then passed. The original log did
not identify the pending jobs or the worker stacks, so the cause could
have been delayed work, a terminated worker or a result awaiting poll.

A fresh shared-desktop discovery exercise ran 5,134 cases, with 50
skips and no failures. The same test also passed 60 consecutive runs
in one Windows process while discovery was running, including 1,020
drains. The longest drain was 0.578 s, against the 5 s deadline.
During that interval, the discovery process held about 20 GiB of RAM
and one host sample reported under 2 GiB free. Both runs used synthetic
test PNGs in private temporary folders. Neither repeated the timeout.

The failure message now records pending keys, the main and thumbnail
queues, completed results, and each reader's liveness, last job and
stack. A test deliberately holds one worker while a second read waits
in the queue and verifies that the message distinguishes them. The
drain checks for remaining work after polling, so it only reports a
timeout if the pending set is still populated at the deadline.

If the failure returns, compare the pending keys to the queue and
result snapshots. An active decoder or filesystem stack identifies
where to measure elapsed time. A dead worker with pending jobs or a
worker idle in the queue while a key is absent from both queues and
results points to a different failure. The queues and thread stacks
are sampled in succession, so an individual sample can straddle a
job's handoff.

A second bounded Windows run exercised the exact scroll test 60 times
while separate shared-desktop processes ran 178 terrain and Temple
route tests and 119 cavern-retouch and game UI tests. It used the real
gallery readers with synthetic PNGs in private temporary folders. All
60 scroll tests and both load processes passed. Across 1,020 drains,
the longest wait was 0.250 s against the 5 s deadline. The diagnostic
never reported a pending read at deadline. The intermittent timeout
remains under observation.
