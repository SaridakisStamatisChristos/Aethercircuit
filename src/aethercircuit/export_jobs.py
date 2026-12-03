"""Single bounded local export worker; never shares a mutable editor revision."""
from threading import Thread,Event,Lock

class ExportJobs:
    def __init__(self):
        self.lock=Lock();self.job=None;self.thread=None;self.cancel_event=None;self.serial=0

    def status(self,job_id=None):
        with self.lock:
            if self.job is None:return None
            if job_id is not None and job_id!=self.job["id"]:raise ValueError("stale export job")
            return dict(self.job)

    def start(self,revision,name,task):
        with self.lock:
            if self.thread is not None and self.thread.is_alive():raise ValueError("export already running")
            self.serial+=1;event=Event();self.cancel_event=event
            self.job={"id":self.serial,"revision":revision,"name":name,"state":"running","error":None}
            def work():
                try:result=task(event.is_set);state="done";error=None
                except Exception as e:result=None;state="cancelled" if event.is_set() else "failed";error=str(e)
                with self.lock:self.job.update(state=state,error=error,result=result)
            self.thread=Thread(target=work,daemon=True,name="aether-export");self.thread.start()
            return dict(self.job)

    def cancel(self,job_id):
        with self.lock:
            if self.job is None or self.job["id"]!=job_id:raise ValueError("stale export job")
            if self.job["state"]=="running":self.cancel_event.set()
            return dict(self.job)

    def close(self):
        with self.lock:
            if self.cancel_event:self.cancel_event.set()
            thread=self.thread
        if thread:thread.join(timeout=130)
