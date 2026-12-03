import itertools
import random
import tempfile
import unittest
from pathlib import Path
from aethercircuit.isa import assemble
from aethercircuit.cpu_extended import from_assembly,retirements
from aethercircuit.pipeline import run_pipeline
from aethercircuit.cache import Cache,CacheConfig,trace
from aethercircuit.curriculum import run_curriculum,debug,grade

ROOT=Path(__file__).resolve().parents[1]
def architectural(rows):return [{k:v for k,v in row.items() if k not in ("tick","cycle")} for row in rows]

class CampaignJPipeline(unittest.TestCase):
    def test_pipeline_retirement_forward_load_stall_flush_cache(self):
        source=(ROOT/"examples/architecture/pipeline-hazard.asm").read_text(encoding="utf-8")
        for w in (8,16):
            p=from_assembly(source,w);want=architectural(list(retirements(p["project"])))
            for config in (None,CacheConfig(sets=1,ways=1,block_words=1,width=w),CacheConfig(sets=2,ways=2,block_words=2,width=w,write_policy="write-through")):
                report=run_pipeline(p["assembly"]["words"],w,config)
                self.assertEqual(report["status"],"HALTED")
                self.assertEqual(architectural(report["retirements"]),want)
                self.assertGreater(report["stats"]["forwarded"],0)
                self.assertGreater(report["stats"]["load_use_stalls"],0)
                self.assertGreater(report["stats"]["flushed_instructions"],0)
                self.assertEqual(report["memory"][20],0)
                if config:self.assertGreater(report["stats"]["memory_stalls"],0)
    def test_call_and_ret_pipeline_and_speculative_unknown(self):
        for source in ((ROOT/"examples/architecture/stack-call.asm").read_text(encoding="utf-8"),"LDI R0, 0\nJZ done\n.word 1\ndone: HALT"):
            p=from_assembly(source,8);report=run_pipeline(p["assembly"]["words"],8)
            self.assertEqual(report["status"],"HALTED")
            self.assertEqual(architectural(report["retirements"]),architectural(list(retirements(p["project"]))))
        self.assertEqual(run_pipeline(assemble("JMP 0")["words"],max_cycles=12)["status"],"LIMIT")
        self.assertEqual(run_pipeline(assemble("POP R0")["words"])["status"],"FAULT")

    def test_cache_independent_reference(self):
        rng=random.Random(921)
        for repl,policy,ways in itertools.product(("fifo","lru"),("write-back","write-through"),(1,2)):
            cfg=CacheConfig(sets=2,ways=ways,block_words=2,replacement=repl,write_policy=policy,width=8)
            c=Cache(cfg);ref=[0]*256;sets=[[] for _ in range(2)];hits=misses=wb=0;dirty=set()
            for _ in range(100):
                address=rng.randrange(16);block=address//2;s=block%2
                write=rng.randrange(2);value=rng.randrange(256)
                hit=block in sets[s]
                if hit:
                    hits+=1
                    if repl=="lru":sets[s].remove(block);sets[s].append(block)
                else:
                    misses+=1
                    if len(sets[s])==ways:
                        evicted=sets[s].pop(0)
                        if evicted in dirty:dirty.remove(evicted);wb+=1
                    sets[s].append(block)
                if write:
                    ref[address]=value
                    if policy=="write-back":dirty.add(block)
                row=c.access("write" if write else "read",address,value if write else None)
                self.assertEqual(row["hit"],hit);self.assertEqual(row["value"],ref[address]);self.assertEqual(c.logical_memory(),ref)
            self.assertEqual((c.stats["hits"],c.stats["misses"],c.stats["writebacks"]),(hits,misses,wb))
            self.assertEqual(c.flush()["writebacks"],len(dirty));self.assertEqual(c.memory,ref)
            c.reset();self.assertEqual(c.logical_memory(),ref);self.assertEqual(c.stats["hits"],0)
            c.reset(False);self.assertEqual(c.logical_memory(),[0]*256)
        with self.assertRaises(ValueError):Cache(CacheConfig(sets=3))
        with self.assertRaises(ValueError):Cache().access("read",256)

    def test_curriculum_and_wrong_answer_debugger(self):
        result=run_curriculum(ROOT/"examples/curriculum.json")
        self.assertTrue(all(x["pass"] for x in result),result)
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/"wrong.asm").write_text("HALT",encoding="utf-8")
            lesson={"id":"wrong","kind":"cpu","title":"Wrong","hints":[],"rubric":{"final":{"registers":[1,0,0,0]}},"source":"wrong.asm","width":8}
            self.assertFalse(grade(lesson,p)["pass"])
        p=from_assembly("LDI R0, 1\nLDI R1, 2\nHALT")["project"]
        self.assertEqual(debug(p,limit=1)["reason"],"instruction_limit")
        self.assertEqual(debug(p,breakpoints=[1])["reason"],"retired_breakpoint")
        self.assertEqual(debug(p,watchpoints=["r0"])["reason"],"watchpoint:r0")
        self.assertTrue(debug(p,expected={"registers":[1,2,0,0]})["state_comparison"]["registers"]["pass"])
