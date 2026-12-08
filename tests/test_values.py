import json
from pathlib import Path
import unittest
from dbnavi.core import NaviError
from dbnavi.values import encode_native_text

ROOT=Path(__file__).resolve().parents[1]
EXT=ROOT/'spec/extensions/canonical-values'

class ValueTests(unittest.TestCase):
    def test_shared_vectors(self):
        import jsonschema
        schema=json.loads((EXT/'value.schema.json').read_text())
        for v in json.loads((EXT/'vectors.json').read_text()):
            with self.subTest(native=v['native'], input=str(v['input'])[:80]):
                if 'error' in v:
                    with self.assertRaises(NaviError) as cm:
                        encode_native_text(v['native'],v['input'])
                    self.assertEqual(cm.exception.code,v['error'])
                else:
                    actual=encode_native_text(v['native'],v['input'])
                    self.assertEqual(actual,v['expected'])
                    jsonschema.validate(actual,schema)

    def test_null_is_distinct(self):
        self.assertIsNone(encode_native_text('jsonb',None))
        self.assertEqual(encode_native_text('jsonb','null'),{'type':'json','format':'jsonb','value':'null'})

    def test_utf8_size_limit(self):
        with self.assertRaises(NaviError) as cm:
            encode_native_text('json','"'+'한'*90000+'"')
        self.assertEqual(cm.exception.code,'RESULT_LIMIT')

    def test_no_inferred_float_or_type_coercion(self):
        for native,value in [('numeric',0.1),('float8','1.2'),('numeric','+1.2')]:
            with self.subTest(native=native,value=value),self.assertRaises(NaviError):
                encode_native_text(native,value)
