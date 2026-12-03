"""Independent analytic analog and explicit sampled-bridge acceptance."""
import math
import unittest
from aethercircuit.analog import dc,transient,ac,AnalogError
from aethercircuit.mixed import comparator,run_mixed
from aethercircuit.analog_plot import plot
from aethercircuit.render import svg
from test_sim import project,inst,net,stim

def circuit(nodes,*components):
    return {"schema_version":1,"kind":"aether-analog","name":"Experiment","nodes":["0",*nodes],"components":list(components)}
def R(id,p,n,value):return dict(id=id,kind="R",p=p,n=n,value=value)
def V(id,p,n,dc=0,**kw):return dict(id=id,kind="V",p=p,n=n,dc=dc,**kw)
def I(id,p,n,dc):return dict(id=id,kind="I",p=p,n=n,dc=dc)
def C(id,p,n,value,initial=0):return dict(id=id,kind="C",p=p,n=n,value=value,initial=initial)
def L(id,p,n,value,initial=0):return dict(id=id,kind="L",p=p,n=n,value=value,initial=initial)

class CampaignI(unittest.TestCase):
    def test_dc_divider_superposition_kcl_and_singular(self):
        def solve(v,i):
            p=circuit(["in","out"],V("V","in","0",v),R("R1","in","out",1000),R("R2","out","0",2000),I("I","0","out",i))
            result=dc(p);self.assertLess(result["kcl_residual"],1e-12)
            self.assertAlmostEqual(result["voltages"]["out"],(v/1000+i)/(1/1000+1/2000))
            return result
        a,b,c=solve(3,0),solve(0,.001),solve(3,.001)
        self.assertAlmostEqual(a["voltages"]["out"]+b["voltages"]["out"],c["voltages"]["out"])
        with self.assertRaisesRegex(AnalogError,"SINGULAR"):dc(circuit(["a","b"],R("R","a","b",10)))
        with self.assertRaisesRegex(AnalogError,"INCONSISTENT"):dc(circuit(["a"],V("V1","a","0",1),V("V2","a","0",2)))
        with self.assertRaises(ValueError):dc(circuit(["a"],R("R","a","0",float("nan"))))

    def test_rc_rl_refinement(self):
        def rc(dt):
            p=circuit(["in","out"],V("V","in","0",0,steps=[{"time":1e-8,"value":1}]),R("R","in","out",1000),C("C","out","0",1e-6))
            return transient(p,dt,round(.001/dt))
        def rl(dt):
            p=circuit(["in","out"],V("V","in","0",0,steps=[{"time":1e-8,"value":1}]),R("R","in","out",100),L("L","out","0",.1))
            return transient(p,dt,round(.001/dt))
        exact=1-math.exp(-1)
        a,b=rc(.0001),rc(.00001)
        self.assertLess(abs(b["samples"][-1]["voltages"]["out"]-exact),abs(a["samples"][-1]["voltages"]["out"]-exact))
        self.assertLess(abs(b["samples"][-1]["voltages"]["out"]-exact),.003)
        x,y=rl(.0001),rl(.00001)
        self.assertLess(abs(y["samples"][-1]["currents"]["L"]-exact/100),abs(x["samples"][-1]["currents"]["L"]-exact/100))
        self.assertTrue(all(r["kcl_residual"]<1e-10 for r in b["samples"]))
        self.assertIn("<svg",svg(plot(b,"out")))

    def test_rlc_energy_and_initial_consistency(self):
        p=circuit(["a"],C("C","a","0",1e-3,1),L("L","a","0",1,0),R("R","a","0",100))
        result=transient(p,.001,100)
        energy=[r["energy_j"] for r in result["samples"]]
        self.assertTrue(all(a>=b-1e-12 for a,b in zip(energy,energy[1:])))
        with self.assertRaises(AnalogError):transient(circuit(["a"],V("V","a","0",2),C("C","a","0",1,1)),.01,2)
        q=circuit(["a"],R("R","a","0",1),C("C","a","0",1));del q["components"][1]["initial"]
        with self.assertRaisesRegex(ValueError,"explicit initial"):transient(q,.01,2)

    def test_complex_transfer_low_high_pass_resonance(self):
        fs=[10,100,1000,10000]
        for highpass in (False,True):
            p=circuit(["in","out"],V("V","in","0",ac_magnitude=1),
                      C("C","in" if highpass else "out","out" if highpass else "0",1e-6),
                      R("R","out" if highpass else "in","0" if highpass else "out",1000))
            result=ac(p,fs,"out","in")
            for f,row in zip(fs,result["samples"]):
                z=1j*2*math.pi*f*.001;expected=z/(1+z) if highpass else 1/(1+z)
                actual=row["transfer"];self.assertAlmostEqual(actual["real"],expected.real,places=10);self.assertAlmostEqual(actual["imag"],expected.imag,places=10)
                self.assertAlmostEqual(actual["db"],20*math.log10(abs(expected)),places=9)
                self.assertLess(row["kcl_residual"],1e-10)
            self.assertIn("<svg",svg(plot(result,quantity="db")))
        # Series RLC resonance: resistor output equals source voltage.
        p=circuit(["in","a","out"],V("V","in","0",ac_magnitude=1),L("L","in","a",.01),C("C","a","out",1e-6),R("R","out","0",100))
        f=1/(2*math.pi*math.sqrt(.01*1e-6))
        self.assertAlmostEqual(ac(p,[f],"out","in")["samples"][0]["transfer"]["magnitude"],1.0,places=10)
        with self.assertRaises(ValueError):ac(p,[0])

    def test_diode_bisection_and_nonconvergence(self):
        p=circuit(["in","out"],V("V","in","0",5),R("R","in","out",1000),dict(id="D",kind="D",p="out",n="0",**{"is":1e-12,"nvt":.026}))
        lo,hi=0.0,1.0
        for _ in range(100):
            mid=(lo+hi)/2
            if (5-mid)/1000>1e-12*math.expm1(mid/.026):lo=mid
            else:hi=mid
        result=dc(p,tolerance=1e-12)
        self.assertEqual(result["status"],"SOLVED");self.assertAlmostEqual(result["voltages"]["out"],(lo+hi)/2,places=8)
        self.assertLess(result["kcl_residual"],1e-10)
        self.assertEqual(dc(p,max_iterations=1)["status"],"NONCONVERGENT")
        self.assertEqual(dc(p,initial=[0,1e6,0])["status"],"NONCONVERGENT")

    def test_mixed_sample_hold_hysteresis_reference(self):
        digital=project([inst("drive","switch"),inst("sense","switch")],[net("drive",("drive","out")),net("sense",("sense","out"))])
        analog=circuit(["in","out"],V("V","in","0"),R("R","in","out",1000),C("C","out","0",1e-6))
        config={"schema_version":1,"dt_s":.0001,"tick_stride":1,"steps":20,"stimuli":[stim(1,"drive","1")],"dac":[{"signal":"main/drive","source":"V","levels":{"0":0,"1":1}}],"adc":[{"p":"out","n":"0","driver":"main/sense","low":.4,"high":.6}]}
        result=run_mixed(digital,analog,config)
        self.assertEqual(result,run_mixed(digital,analog,config))
        ref=0.0;last="X"
        for k,row in enumerate(result["samples"]):
            if k:ref=(ref+.1*(1 if k>=2 else 0))/1.1;last="0" if ref<=.4 else "1" if ref>=.6 else last
            self.assertAlmostEqual(row["analog"]["voltages"]["out"],ref,places=10)
            self.assertEqual(row["digital"]["main/sense"],last)
        first=next(row["tick"] for row in result["samples"] if row["digital"]["main/sense"]=="1")
        exact=1+(-math.log(.4)/.1)
        self.assertLessEqual(abs(first-exact),2)
        self.assertEqual(comparator(.5,.4,.6,"1"),"1")
        self.assertEqual(comparator(.5,.4,.6,"1",False),"X")
        config["stimuli"].append(stim(2,"sense","1"))
        with self.assertRaisesRegex(ValueError,"owns"):run_mixed(digital,analog,config)
