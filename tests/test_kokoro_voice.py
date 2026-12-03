import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from aethercircuit.kokoro_voice import voice_options,assets,capabilities
from aethercircuit.narration import mix

class KokoroContract(unittest.TestCase):
    def test_voice_options(self):
        self.assertEqual(voice_options("bf_emma",.9),("bf_emma",.9,"en-gb"))
        for args in (("bad",1,None),("af_heart",float("nan"),None),("af_heart",True,None),("af_heart",2,None),("af_heart",1,"en-gb")):
            with self.assertRaises(ValueError):voice_options(*args)
    def test_missing_corrupt_model_no_network(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(OSError):assets(td)
            (Path(td)/"kokoro-v1.0.int8.onnx").write_bytes(b"bad")
            with self.assertRaises(ValueError):assets(td)
    def test_backend_contract_and_failure_no_output(self):
        doc={"schema_version":1,"fps":24,"frames":24,"backend":"kokoro","segments":[{"start":0,"end":24,"text":"Hello"}]}
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"out.wav"
            with patch("aethercircuit.kokoro_voice.Voice",side_effect=OSError("model missing")):
                with self.assertRaisesRegex(OSError,"model missing"):mix(doc,td,p)
            self.assertFalse(p.exists())
            with patch("aethercircuit.kokoro_voice.Voice") as cls:
                cls.return_value.synth.return_value=([.1]*24001,{"backend":"kokoro-onnx"})
                with self.assertRaisesRegex(ValueError,"longer"):mix(doc,td,p)
            self.assertFalse(p.exists())
            doc["segments"][0]["wav"]="foo.wav";doc["segments"][0]["voice"]="af_heart"
            with self.assertRaisesRegex(ValueError,"supplied WAV"):mix(doc,td,p)

    def test_pinned_fork_installation_record(self):
        import json
        from aethercircuit.kokoro_voice import source_provenance,FORK_URL,FORK_COMMIT
        with patch("aethercircuit.kokoro_voice.distribution") as dist:
            record={"url":FORK_URL,"vcs_info":{"vcs":"git","commit_id":FORK_COMMIT}}
            dist.return_value.read_text.return_value=json.dumps(record)
            self.assertEqual(source_provenance()["commit"],FORK_COMMIT)
            for bad in (None,"{}",json.dumps({**record,"url":"https://github.com/thewh1teagle/kokoro-onnx.git"}),json.dumps({**record,"vcs_info":{"vcs":"git","commit_id":"0"*40}}),"null","[]"):
                dist.return_value.read_text.return_value=bad
                with self.assertRaises(ValueError):source_provenance()
