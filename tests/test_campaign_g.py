"""Independent finite-domain oracles and adversarial acceptance for G."""
import copy
import itertools
import unittest
from aethercircuit import Simulator,compile_design
from aethercircuit.synthesis import synthesize,minimize,parse_expression
from aethercircuit.formal import equivalence,bounded_check
from aethercircuit.timing import static_timing
from aethercircuit.faults import Fault,campaign,campaign_csv,waveform_comparison
from test_sim import project,inst,net,stim

def eval_expr(p,values):
    return Simulator(compile_design(p),[stim(0,"@"+k,v) for k,v in values.items()]).run(0).value_at("main/@out",0)

class CampaignG(unittest.TestCase):
    def test_synthesis_bus_precedence_and_rejection(self):
        p=synthesize("NOT a[2:1] AND b[1:0] XOR a[1:0]",{"a":3,"b":2})
        for a,b in itertools.product(range(8),range(4)):
            expected=(((~(a>>1))&3)&b)^(a&3)
            self.assertEqual(eval_expr(p,{"a":format(a,"03b"),"b":format(b,"02b")}),format(expected,"02b"))
        self.assertEqual(synthesize("a AND b",{"a":1,"b":1}),synthesize("a AND b",{"b":1,"a":1}))
        for invalid in ("a[3]","a AND b[0]","a OR missing","a;exec()", "NOT "*70+"a"):
            with self.assertRaises(ValueError):synthesize(invalid,{"a":2,"b":2})
        self.assertEqual(parse_expression("1 ",{}),("const","1"))

    def test_all_three_variable_truth_tables_and_minimal_cover(self):
        names=["a","b","c"];patterns=list(itertools.product("01-",repeat=3))
        masks=[sum(1<<j for j in range(8) if all(x=="-" or x==y for x,y in zip(p,format(j,"03b")))) for p in patterns]
        for table in range(256):
            terms=[j for j in range(8) if table&(1<<j)]
            result=minimize(names,terms)
            self.assertTrue(result["optimal"])
            for mask,which in ((table,"sop"),(255^table,"pos")):
                options=[(m,3-p.count("-")) for p,m in zip(patterns,masks) if m&~mask==0]
                # Independent DP over coverage bitsets, includes all implicants not just primes.
                dp={0:(0,0)}
                for m,l in options:
                    for seen,cost in list(dp.items()):
                        nxt=seen|m;candidate=(cost[0]+1,cost[1]+l)
                        dp[nxt]=min(dp.get(nxt,(999,999)),candidate)
                got=result[which+"_patterns"]
                cover=0
                for pattern in got:cover|=masks[patterns.index(tuple(pattern))]
                self.assertEqual(cover,mask)
                self.assertEqual((len(got),sum(3-p.count("-") for p in got)),dp[mask])
        result=minimize(names,[1,3,7],work_cap=1)
        self.assertFalse(result["optimal"])
        for j in range(8):
            v=dict(zip(names,format(j,"03b")))
            for k in ("sop","pos","canonical_sop","canonical_pos"):
                self.assertEqual(eval_expr(synthesize(result[k],dict.fromkeys(names,1)),v),str(int(j in (1,3,7))))

    def test_combinational_miter_carry_witness_limits(self):
        a=synthesize("(a AND b) OR (a AND c) OR (b AND c)",dict.fromkeys("abc",1))
        b=synthesize("(a AND b) OR (c AND (a XOR b))",dict.fromkeys("abc",1))
        c=synthesize("(a AND b) XOR c",dict.fromkeys("abc",1))
        inputs={"main/@"+k:"main/@"+k for k in "abc"};outputs={"main/@out":"main/@out"}
        aa,bb,cc=map(compile_design,(a,b,c))
        self.assertEqual(equivalence(aa,bb,inputs,outputs)["status"],"EQUIVALENT")
        result=equivalence(aa,cc,inputs,outputs)
        self.assertEqual(result["status"],"DIFFERENT")
        self.assertNotEqual(result["differences"][0]["left_value"],result["differences"][0]["right_value"])
        self.assertEqual(equivalence(aa,bb,inputs,outputs,max_rows=1)["status"],"UNKNOWN")
        self.assertEqual(equivalence(aa,bb,inputs,outputs,timeout=0)["status"],"UNKNOWN")
        with self.assertRaises(ValueError):equivalence(aa,bb,{},outputs)
        with self.assertRaises(ValueError):equivalence(aa,bb,inputs,{"missing":"main/@out"})
        p=copy.deepcopy(a);p["modules"][0]["instances"][0]["params"]["delay"]=1
        with self.assertRaises(ValueError):equivalence(compile_design(p),bb,inputs,outputs)

    def test_miter_arithmetic_independent_encoding(self):
        p=project([inst("a","switch",width=3),inst("b","switch",width=3),inst("c","switch"),inst("add","add",width=3)],
          [net("a",("a","out"),("add","a"),width=3),net("b",("b","out"),("add","b"),width=3),net("c",("c","out"),("add","cin")),net("z",("add","out"),width=3),net("carry",("add","carry")),net("overflow",("add","overflow"))])
        d=compile_design(p);i={"main/"+k:"main/"+k for k in "abc"};o={k:k for k in ("main/z","main/carry","main/overflow")}
        self.assertEqual(equivalence(d,d,i,o)["checked"],128)

    def counter(self):
        return project([inst("clk","switch"),inst("rst","switch"),inst("en","switch"),inst("q","counter",width=2)],
          [net("clk",("clk","out"),("q","clk")),net("rst",("rst","out"),("q","reset")),net("en",("en","out"),("q","en")),net("q",("q","out"),width=2)])
    def test_bounded_reset_and_response(self):
        d=compile_design(self.counter())
        kwargs={"clock":"main/clk","reset":"main/rst","inputs":["main/en"]}
        # At zero steps the reset value is known, but a single enabled step violates it.
        p={"kind":"safety","predicate":{"signal":"main/q","value":"00"}}
        self.assertEqual(bounded_check(d,depth=0,assertion=p,**kwargs)["status"],"NO_COUNTEREXAMPLE_WITHIN_BOUND")
        result=bounded_check(d,depth=1,assertion=p,**kwargs)
        self.assertEqual((result["status"],result["violation_step"]),("COUNTEREXAMPLE",1))
        self.assertEqual(Simulator(d,result["stimuli"]).run(3).trace_hash(),result["replay_hash"])
        # Independent finite-state reachability: every 2-bit count after k enable choices.
        for k in range(4):
            expected={sum(row)%4 for row in itertools.product((0,1),repeat=k)}
            self.assertEqual(expected,set(range(k+1)))
        response={"kind":"response","trigger":{"signal":"main/q","value":"00"},"target":{"signal":"main/q","value":"01"},"within":2}
        self.assertEqual(bounded_check(d,depth=1,assertion=response,**kwargs)["status"],"NO_COUNTEREXAMPLE_WITHIN_BOUND")
        self.assertEqual(bounded_check(d,depth=2,assertion=response,**kwargs)["violation_step"],2)
        self.assertEqual(bounded_check(d,depth=3,assertion=p,timeout=0,**kwargs)["status"],"UNKNOWN")

    def test_timing_path_enumeration_domains_and_cycle(self):
        p=project([inst("clk","clock"),inst("rst","constant"),inst("en","constant",initial="1"),inst("r","register",delay=2),inst("a","not",delay=3),inst("b","buf",delay=5),inst("g","and",delay=4),inst("z","register")],
            [net("clk",("clk","out"),("r","clk"),("z","clk")),net("rst",("rst","out"),("r","reset"),("z","reset")),net("en",("en","out"),("r","en"),("z","en")),net("r",("r","out"),("r","d"),("a","a"),("b","a")),net("a",("a","out"),("g","a")),net("b",("b","out"),("g","b")),net("g",("g","out"),("z","d")),net("z",("z","out"))])
        result=static_timing(compile_design(p),{"main/clk":12})
        row=next(x for x in result["paths"] if x["capture"]=="main/z")
        paths=[2+3+4,2+5+4]
        self.assertEqual((row["min"],row["max"],row["setup_slack"]),(min(paths),max(paths),12-max(paths)))
        self.assertEqual(row["max_path"],["main/r","main/b","main/g","main/z"])
        self.assertFalse(static_timing(compile_design(p),{})["paths"])
        q=project([inst("a","not")],[net("a",("a","a"),("a","out"))])
        self.assertEqual(static_timing(compile_design(q),{})["status"],"UNSUPPORTED")

    def test_fault_coverage_independent_truth_and_transient(self):
        p=synthesize("a AND b",{"a":1,"b":1});d=compile_design(p)
        bench={"until":4,"seed":3,"stimuli":[stim(0,"@a","0"),stim(0,"@b","1"),stim(2,"@a","1")]}
        original=Simulator(d,bench["stimuli"]).run(4).trace_hash()
        faults=[Fault("stuck0","main/@out",0),Fault("stuck1","main/@out",0),Fault("stuck1","main/@b",0),Fault("flip","main/@out",0,3,4),Fault("delay","main/g0",delay=1),Fault("stuck0","missing",0)]
        result=campaign(d,bench,["main/@out"],faults)
        self.assertEqual(result["counts"],{"DETECTED":4,"UNDETECTED":1,"INVALID":1,"TIMEOUT":0})
        self.assertEqual(result["coverage"],4/5)
        self.assertEqual(result["cases"][3]["witness"]["tick"],3)
        s=Simulator(d,bench["stimuli"],fault=faults[3]).run(4)
        self.assertEqual([s.value_at("main/@out",t) for t in (2,3,4)],["1","0","1"])
        self.assertEqual(Simulator(d,bench["stimuli"]).run(4).trace_hash(),original)
        self.assertEqual(result,campaign(d,bench,["main/@out"],faults))
        self.assertIn("DETECTED",campaign_csv(result))
        self.assertEqual(waveform_comparison(d,bench,["main/@out"],faults[0],width=320,height=240).size,(640,272))
