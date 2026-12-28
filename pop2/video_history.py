"""The same export controls in the replay editor and in the library."""

from dataclasses import dataclass, field
import os
import subprocess
import sys

from pop2.campaign_timer import format_time
from pop2.menu_theme import c
from pop2.video_jobs import Exports, Job


def open_video(path):
    if path.suffix.lower() not in ('.mp4', '.avi') or not path.is_file():
        raise FileNotFoundError
    if sys.platform == 'win32':
        os.startfile(str(path))
    else:
        subprocess.Popen(['open' if sys.platform == 'darwin' else 'xdg-open', str(path)],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def eta(seconds):
    if seconds is None:
        return 'Estimating time'
    if seconds < 60:
        return f'About {seconds} s left'
    minutes, seconds = divmod(seconds, 60)
    if minutes < 10:
        return f'About {minutes} min {seconds:02d} s left'
    return f'About {minutes} min left'


def size_label(count):
    if count >= 1_000_000_000:
        return f'{count / 1_000_000_000:.2f} GB'
    if count >= 1_000_000:
        return f'{count / 1_000_000:.1f} MB'
    return f'{max(1, round(count / 1000))} KB'


@dataclass
class VideoHistory:
    queue: Exports = field(default_factory=Exports)
    job: Job | None = None
    confirm: bool = False
    message: str = ''

    @property
    def title(self):
        for job in reversed(self.queue.pending):
            return 'Exports  II' if job.paused else f'Exports  {job.percent}%'
        return 'Exports'

    def open(self, page, job=None):
        active = self.queue.pending
        self.job = job or (active[-1] if active else next(iter(self.queue.jobs), None))
        self.confirm, self.message = False, ''
        page.focus = 'back'

    @property
    def controls(self):
        from pop2.hall_view import CLOSE, DETAILS, FILTER

        result = {}
        job = self.job
        if job:
            if len(self.queue.jobs) > 1 and not self.confirm:
                result['older'] = (48, 69, 84, 97)
                result['newer'] = (428, 69, 464, 97)
            if job.saved:
                result.update(play_video=FILTER, folder=DETAILS)
            elif not job.finished and not job.cancelling:
                if self.confirm:
                    return {'keep': (70, 294, 244, 325), 'discard': (268, 294, 442, 325)}
                result.update(pause_video=FILTER, cancel_video=DETAILS)
        result['back'] = CLOSE
        return result

    def refresh(self, page):
        if self.job and self.job.finished:
            self.confirm = False
        if page.focus not in self.controls:
            page.focus = 'back'

    def back(self, page):
        if self.confirm:
            self.confirm = False
            page.focus = 'cancel_video'
            return True
        return False

    def step(self, page, delta):
        jobs = self.queue.jobs
        if self.confirm or len(jobs) < 2:
            return False
        self.job = jobs[(jobs.index(self.job) + delta) % len(jobs)]
        self.message = ''
        self.refresh(page)
        return True

    def activate(self, page):
        self.message = ''
        key, job = page.focus, self.job
        if key not in self.controls:
            self.refresh(page)
        elif key in ('older', 'newer'):
            self.step(page, 1 if key == 'older' else -1)
        elif key == 'pause_video':
            self.queue.pause(job)
        elif key == 'cancel_video':
            self.confirm, page.focus = True, 'keep'
        elif key in ('keep', 'discard'):
            self.confirm = False
            if key == 'discard':
                self.queue.cancel(job)
            page.focus = 'back'
        elif key in ('play_video', 'folder'):
            try:
                if key == 'play_video':
                    open_video(job.path)
                else:
                    from pop2.screenshot_gallery import open_capture_folder

                    open_capture_folder(job.path.parent)
            except OSError:
                self.message = 'Cannot open this video.' if key == 'play_video' else 'Folder unavailable.'
        return 'changed'

    def draw(self, view):
        view.title('Exports')
        job, jobs = self.job, self.queue.jobs
        if not job:
            view.text('No exports this session', 256, 145, view.gold)
            view.text('Open a replay and press E to export.', 256, 176, view.white, width=398)
            view.text('You can keep playing while it saves.', 256, 209, view.muted, width=398)
            view.button('back', 'Back')
            return
        if 'older' in view.boxes:
            view.arrow_button('older', -1)
            view.arrow_button('newer', 1)
        index = len(jobs) - jobs.index(job)
        view.text(f'Video {index} of {len(jobs)}', 240, 83, view.white, 'right', 143)
        view.diamond(256, 83, view.gold, 3)
        count = len(self.queue.pending)
        view.text(f'{count} pending' if count else 'This session', 272, 83, view.white, 'left', 143)
        if job.filter_name:
            view.text(job.filter_name, 256, 108, view.gold, width=402)
        view.text(job.path.name, 256, 130 if job.filter_name else 120, view.gold if not job.filter_name else view.white,
                  width=402, shorten=True)
        y = 153 if job.filter_name else 146
        view.text(format_time(job.total) if job.total else 'With story', 48, y, view.white, 'left', 125)
        view.text(f'{512 * job.scale} x {384 * job.scale}', 256, y, view.white)
        view.text(job.encoder, 464, y, view.white, 'right', 135)
        view.text(job.label, 48, 183, view.gold, 'left', 285)
        view.text(f'{job.percent}%', 464, 183, view.gold, 'right')
        view.draw.rectangle((48, 198, 464, 208), fill=c('#222222'), outline=c('#626262'))
        if job.percent:
            view.draw.rectangle((50, 200, 49 + round(413 * job.percent / 100), 206), fill=view.gold)
        hint = 'Back to continue playing.'
        if job.saved:
            status = 'Video ready' if job.status == 'saved' else 'Saved with incomplete audio.'
            if job.byte_count and job.status == 'saved':
                status += '    ' + size_label(job.byte_count)
            view.button('play_video', 'Play video')
            view.button('folder', 'Open folder')
            hint = 'Saved in ' + (job.path.parent.name or str(job.path.parent))
        elif job.finished:
            status = {'cancelled': 'Your files were left untouched.', 'failed': 'Check free space or try CPU.',
                      'shader_changed': 'Check the shader in Display settings.',
                      'filter_size': 'Try a lower resolution.',
                      'filter_failed': 'Try Original or another filter.',
                      'story_failed': 'Check game files or try Full run.',
                      'space': 'Free up space or choose another drive.',
                      'conflict': 'The file changed while exporting.'}[job.status]
            hint = 'Choose a new file name.' if job.status == 'conflict' else hint
        elif job.cancelling:
            status = 'Discarding the temporary video.'
        else:
            status = ('Resume to continue the queue.' if job.paused else
                      'Waiting for an earlier export.' if job.status == 'waiting' else eta(job.remaining))
            if self.confirm:
                view.text('Cancel this export?', 256, 266, view.gold)
                view.button('keep', 'Keep export')
                view.button('discard', 'Cancel export')
                return
            view.button('pause_video', 'Resume' if job.paused else 'Pause')
            view.button('cancel_video', 'Cancel')
            hint = 'You can leave this page and keep playing.'
        view.text(status, 256, 231, view.white, width=404)
        view.text(self.message or hint, 256, 268, view.muted, width=404, shorten=True)
        view.button('back', 'Back')
