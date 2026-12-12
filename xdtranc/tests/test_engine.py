import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from engine import inspect_project,run,command,provider,normalize_cangjie,_enum_cangjie,_normalize_cangjie_target,source_path_allowed,_summarize_tests,_add_chunks,_attach_contracts,parse_diagnostics,_validate_patch,_change_stats,restore_snapshot
from c_runtime import detect as detect_c_runtime, summarize as summarize_c_runtime
class Tests(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.base=Path(self.t.name);self.src=self.base/'src';self.src.mkdir();(self.src/'main.cpp').write_text('#include <iostream>\nclass Demo {};\nint main(){return 0;}\n')
 def tearDown(self):self.t.cleanup()
 def test_analysis(self):
  p=inspect_project(self.src);self.assertEqual(p['source_lines'],3);self.assertEqual(p['files'][0]['symbols'],['Demo'])
 def test_report(self):
  r=run(self.src,self.base/'out');self.assertFalse(r['formal_acceptance']);self.assertIsNone(r['test_failure_rate'])
 def test_nested(self):
  with self.assertRaises(ValueError):run(self.src,self.src/'out')
 def test_history(self):
  run(self.src,self.base/'out')
  with self.assertRaises(ValueError):run(self.src,self.base/'out')
 def test_command_gate(self):self.assertEqual(command(['bad'],self.src,False)['status'],'blocked')
 def test_upload_gate(self):
  with self.assertRaises(ValueError):provider({},[])
 def test_budget(self):
  (self.src/'large.cpp').write_text('a'*1001)
  with self.assertRaises(ValueError):inspect_project(self.src,1000)
 def test_mock_conversion(self):
  with patch('engine.provider',return_value={'code':'package migration','unsupported':[]}):r=run(self.src,self.base/'out',{},'convert')
  self.assertEqual(r['compile']['status'],'blocked');self.assertTrue((self.base/'out/S0/src/chunk_0001.cj').exists())
 def test_failure(self):
  with patch('engine.provider',side_effect=ValueError('test')):r=run(self.src,self.base/'out',{},'convert')
  self.assertEqual(r['status'],'failed')
 def test_ascii_workaround(self):
  t=self.base/'中文目标';(t/'src').mkdir(parents=True);(t/'cjpm.toml').write_text('x',encoding='utf-8');(t/'src'/'a.cj').write_text('package migration',encoding='utf-8')
  seen={}
  class P:pass
  def fake(argv,cwd,**kw):
   seen['cwd']=str(cwd);seen['copied']=(Path(cwd)/'src'/'a.cj').exists() and (Path(cwd)/'cjpm.toml').exists();p=P();p.returncode=0;p.stdout='ok';p.stderr='';return p
  with patch('engine._requires_ascii_workaround',return_value=True),patch('engine.subprocess.run',side_effect=fake):
   r=command(['cjpm','build'],t,True)
  self.assertEqual(r['status'],'passed');self.assertTrue(seen['cwd'].isascii());self.assertTrue(seen['copied']);self.assertTrue(r['ascii_workdir'])
 def test_ascii_path_keeps_cwd(self):
  with patch('engine.subprocess.run') as m:
   m.return_value=type('P',(),{'returncode':0,'stdout':'','stderr':''})()
   r=command(['cjpm','build'],self.src,True)
  self.assertNotIn('ascii_workdir',r);self.assertEqual(m.call_args.kwargs['cwd'],self.src)
 def test_top_level_chunk_keeps_main(self):
  text='#include <string>\nstruct A {\n int x;\n};\n\nint main() {\n'+''.join(f' int v{i}={i};\n' for i in range(40))+' return 0;\n}\n'
  chunks=[];w=[];_add_chunks('x.cpp',text,300,chunks,w);_attach_contracts(chunks)
  mains=[c for c in chunks if c.get('entry')]
  self.assertEqual(len(mains),1);self.assertEqual([u['name'] for u in mains[0]['units']],['main']);self.assertTrue(mains[0]['text'].rstrip().endswith('}'))
 def test_namespace_and_class_fragments(self):
  text='''namespace demo {
class Big {
 private:
  int x;
 public:
  Big() : x(0) {}
  int add(int v) { return x + v; }
  int get() const { return x; }
};
int free_fn() { return 1; }
}
'''
  chunks=[];w=[];_add_chunks('x.cpp',text,120,chunks,w);_attach_contracts(chunks)
  self.assertEqual([c.get('fragment') for c in chunks],['skeleton','method',None])
  self.assertEqual(chunks[0]['scope'],['demo'])
  self.assertEqual(chunks[0]['container']['name'],'Big')
  self.assertEqual([u['name'] for u in chunks[0]['units']],['Big'])
  self.assertIn('class Big',chunks[0]['text'])
  self.assertIn('int add(',chunks[1]['text'])
  self.assertEqual(chunks[2]['units'][0]['qualified'],'demo.free_fn')

 def test_using_namespace_is_not_a_chunk(self):
  text='using namespace tinyxml2;\nint f() { return 1; }\n'
  chunks=[];w=[];_add_chunks('x.cpp',text,1000,chunks,w)
  self.assertEqual(len(chunks),1)
  self.assertNotIn('using namespace',chunks[0]['text'])

 def test_header_prototypes_are_skipped(self):
  text='int square(int x);\nint cube(int x);\n'
  chunks=[];w=[];_add_chunks('include/math.h',text,1000,chunks,w)
  self.assertEqual(chunks,[])

 def test_header_inline_definition_is_kept(self):
  text='inline int square(int x) { return x * x; }\n'
  chunks=[];w=[];_add_chunks('include/math.h',text,1000,chunks,w)
  self.assertEqual(len(chunks),1)

 def test_simple_enum_is_generated_deterministically(self):
  chunk={'units':[{'kind':'enum','name':'XMLError'}],'text':'enum XMLError { XML_SUCCESS = 0, XML_NO_ATTRIBUTE };'}
  code=_enum_cangjie(chunk)
  self.assertIn('public enum XMLError',code)
  self.assertIn('| XML_SUCCESS',code)
  self.assertIn('| XML_NO_ATTRIBUTE',code)

 def test_inheritance_normalization_opens_base_and_raises_visibility(self):
  t=tempfile.TemporaryDirectory();target=Path(t.name);(target/'src').mkdir()
  (target/'src'/'base.cj').write_text('package migration\n\npublic class Base {\n    public func CloseElement(): Unit { throw Exception("TODO") }\n}\n',encoding='utf-8')
  (target/'src'/'child.cj').write_text('package migration\n\npublic class Child <: Base {\n    protected func CloseElement(): Unit { throw Exception("TODO") }\n}\n',encoding='utf-8')
  _normalize_cangjie_target(target)
  self.assertIn('public open func CloseElement',(target/'src'/'base.cj').read_text(encoding='utf-8'))
  self.assertIn('public func CloseElement',(target/'src'/'child.cj').read_text(encoding='utf-8'))
  t.cleanup()

 def test_const_modifier_is_normalized(self):
  t=tempfile.TemporaryDirectory();target=Path(t.name);(target/'src').mkdir()
  (target/'src'/'consts.cj').write_text('package migration\n\npublic const TIXML2_MAJOR_VERSION: Int32 = 11\nconst let NUM_ENTITIES: Int32 = 5\n',encoding='utf-8')
  _normalize_cangjie_target(target)
  text=(target/'src'/'consts.cj').read_text(encoding='utf-8')
  self.assertIn('public let TIXML2_MAJOR_VERSION',text)
  self.assertIn('let NUM_ENTITIES',text)
  self.assertNotIn('const ',text)
  t.cleanup()

 def test_redundant_std_ffi_import_is_removed(self):
  t=tempfile.TemporaryDirectory();target=Path(t.name);(target/'src').mkdir()
  (target/'src'/'globals.cj').write_text('package migration\n\nimport std.ffi.*\n\ninternal var writeBoolTrue: CString = unsafe { LibC.mallocCString("true") }\n',encoding='utf-8')
  _normalize_cangjie_target(target)
  text=(target/'src'/'globals.cj').read_text(encoding='utf-8')
  self.assertNotIn('import std.ffi',text)
  self.assertNotIn('*',text)
  self.assertIn('LibC.mallocCString',text)
  t.cleanup()

 def test_missing_base_method_is_added_for_override(self):
  t=tempfile.TemporaryDirectory();target=Path(t.name);(target/'src').mkdir()
  (target/'src'/'base.cj').write_text('package migration\n\npublic open class Base {\n}\n',encoding='utf-8')
  (target/'src'/'child.cj').write_text('package migration\n\npublic open class Child <: Base {\n    protected override func ParseDeep(p: CPointer<UInt8>): CPointer<UInt8> { throw Exception("TODO") }\n}\n',encoding='utf-8')
  _normalize_cangjie_target(target)
  self.assertIn('protected open func ParseDeep',(target/'src'/'base.cj').read_text(encoding='utf-8'))
  t.cleanup()

 def test_static_instance_name_collision_is_renamed(self):
  t=tempfile.TemporaryDirectory();target=Path(t.name);(target/'src').mkdir()
  code=('package migration\n\nextend Node {\n    public func DeleteAttribute(name: CString): Unit { throw Exception("TODO") }\n    private static func DeleteAttribute(node: Node): Unit { throw Exception("TODO") }\n}\n')
  (target/'src'/'node.cj').write_text(code,encoding='utf-8')
  _normalize_cangjie_target(target,static_collisions=True)
  fixed=(target/'src'/'node.cj').read_text(encoding='utf-8')
  self.assertIn('static func DeleteAttributeStatic',fixed)
  t.cleanup()

 def test_normalize_cangjie_keywords(self):
  code='abstract class A { abstract func f(): Int64 }\nlet quote = 1\n'
  fixed=normalize_cangjie(code)
  self.assertIn('func f()',fixed)
  self.assertNotIn('abstract func',fixed)
  self.assertIn('quoteChar',fixed)

 def test_source_root_path_gate(self):
  roots=['real-projects/tinyxml2']
  self.assertTrue(source_path_allowed('real-projects/tinyxml2/src/a.cpp',roots))
  self.assertFalse(source_path_allowed('real-projects/tinyxml2-extra/a.cpp',roots))
  self.assertFalse(source_path_allowed('real-projects/tinyxml2/../trojan/a.cpp',roots))
  self.assertFalse(source_path_allowed('C:/tmp/a.cpp',roots))

 def test_zero_tests_are_missing(self):
  result=_summarize_tests({'status':'passed','stdout':'TOTAL: 0\n','stderr':''})
  self.assertEqual(result['status'],'missing')
  self.assertEqual(result['reason'],'no_tests_executed')

 def test_failed_tests_are_reported(self):
  result=_summarize_tests({'status':'passed','stdout':'TOTAL=15 FAILED=2\n','stderr':''})
  self.assertEqual(result['status'],'failed')
  self.assertEqual(result['failed'],2)

 def test_passed_tests_keep_counts(self):
  result=_summarize_tests({'status':'passed','stdout':'TOTAL=15 FAILED=0\n','stderr':''})
  self.assertEqual(result['status'],'passed')
  self.assertEqual(result['total'],15)

 def test_provider_rejects_outside_source_root(self):
  config={'approve_source_upload':True,'allowed_source_roots':['real-projects/tinyxml2'],'endpoint':'https://example.invalid','api_key_env':'NO_SUCH_KEY'}
  with self.assertRaisesRegex(ValueError,'source_root_not_allowed'):
   provider(config,[],source_path='real-projects/trojan/src/a.cpp')

 def test_c_runtime_boundaries(self):
  text='void f(){ va_list ap; vsnprintf(buf, n, fmt, ap); FILE* fp = fopen("x", "r"); }'
  found=detect_c_runtime(text)
  symbols={x['symbol'] for x in found}
  self.assertEqual(symbols, {'va_list','vsnprintf','FILE','fopen'})
  summary=summarize_c_runtime(found)
  self.assertIn(('variadic','unsupported'), {(x['category'],x['strategy']) for x in summary})
  self.assertIn(('file_io','ffi'), {(x['category'],x['strategy']) for x in summary})

 def test_contract_externals(self):
  text='struct A { int x; };\n'+'int main() {\n'+' int v=0;\n'*100+' return 0;\n}\n'
  chunks=[];w=[];_add_chunks('x.cpp',text,300,chunks,w);_attach_contracts(chunks)
  main=[c for c in chunks if c.get('entry')][0];names=[x['name'] for x in main['contract']['externals']]
  self.assertIn('A',names);self.assertNotIn('main',names)
 def test_parse_diagnostics(self):
  sample="error\x1b[0m: 'println' is not accessible in package 'std.env'\n\n ==> C:\\proj\\src\\chunk_0002.cj:3:10:\n\nerror: 'eprintln' is not accessible in package 'std.env'\n ==> C:\\proj\\src\\chunk_0002.cj:4:10:\n"
  ds=parse_diagnostics({'stderr':sample,'stdout':''})
  self.assertEqual(len(ds),2);self.assertEqual([d['category'] for d in ds],['import','import']);self.assertEqual([d['line'] for d in ds],[3,4])
  self.assertEqual(len(parse_diagnostics({'stderr':sample+sample,'stdout':''})),2)
 def test_diagnostic_categories(self):
  self.assertEqual(parse_diagnostics({'stderr':"error: 'main' is missing",'stdout':''})[0]['category'],'missing_entry')
  self.assertEqual(parse_diagnostics({'stderr':"error: 'x' is not a member of class 'A'",'stdout':''})[0]['category'],'unknown_member')
  self.assertEqual(parse_diagnostics({'stderr':'error: expected token ;','stdout':''})[0]['category'],'syntax')
  self.assertEqual(parse_diagnostics({'stderr':'error: type mismatch, expected Int64 got String','stdout':''})[0]['category'],'type_mismatch')
 def test_patch_rejects_escape(self):
  t=self.base/'patch';(t/'src').mkdir(parents=True);(t/'src'/'a.cj').write_text('x')
  self.assertEqual(_validate_patch({'files':{'src/a.cj':'y'}},t)['src/a.cj'],'y')
  with self.assertRaises(ValueError):_validate_patch({'files':{'../evil.cj':'y'}},t)
 def test_change_stats(self):
  old='\n'.join(f'line {i}' for i in range(10))
  _,major_small=_change_stats(old,old+'\nline 10');_,major_big=_change_stats(old,'\n'.join(f'other {i}' for i in range(10)))
  self.assertFalse(major_small);self.assertTrue(major_big)
 def test_repair_loop(self):
  calls={'n':0}
  def fake_command(argv,cwd,approved):
   calls['n']+=1
   if calls['n']==1:return {'status':'failed','returncode':1,'stdout':'','stderr':"error: 'main' is missing\n ==> %s:1:1:\n" % (Path(cwd)/'src'/'chunk_0001.cj')}
   return {'status':'passed','returncode':0,'stdout':'','stderr':''}
  def fake_provider(config,messages,schema='code',source_path=None):
   if schema=='code':return {'code':'package migration','unsupported':[]}
   return {'files':{'src/chunk_0001.cj':'package migration\n\nmain() { println("fixed") }\n'},'unsupported':[]}
  with patch('engine.provider',side_effect=fake_provider),patch('engine.command',side_effect=fake_command):
   r=run(self.src,self.base/'out',{'approve_commands':True,'repair_rounds':3,'approve_repairs':True},'convert')
  self.assertEqual(r['compile']['status'],'passed');self.assertEqual(r['repairs'][0]['status'],'applied');self.assertEqual(r['repairs'][0]['error_count_before'],1);self.assertEqual(r['remaining_diagnostics'],[]);self.assertTrue((self.base/'out/S1/src/chunk_0001.cj').exists())
 def test_major_repair_requires_approval(self):
  calls={'n':0}
  def fake_command(argv,cwd,approved):
   calls['n']+=1
   return {'status':'failed','returncode':1,'stdout':'','stderr':"error: 'main' is missing\n ==> %s:1:1:\n" % (Path(cwd)/'src'/'chunk_0001.cj')}
  def fake_provider(config,messages,schema='code',source_path=None):
   if schema=='code':return {'code':'package migration','unsupported':[]}
   return {'files':{'src/chunk_0001.cj':'package migration\n\n'+'// 大改\n'*50+'main() {}\n'},'unsupported':[]}
  with patch('engine.provider',side_effect=fake_provider),patch('engine.command',side_effect=fake_command):
   r=run(self.src,self.base/'out',{'approve_commands':True,'repair_rounds':3},'convert')
  self.assertEqual(r['repairs'][0]['status'],'awaiting_approval');self.assertEqual(r['status'],'needs_review');self.assertTrue((self.base/'out/repair-1/proposed/src/chunk_0001.cj').exists());self.assertFalse((self.base/'out/target/src/chunk_0001.cj').read_text().startswith('package migration\n\n// 大改'))
 def test_restore_snapshot(self):
  out=self.base/'out';(out/'target'/'src').mkdir(parents=True);(out/'target'/'src'/'a.cj').write_text('new',encoding='utf-8');(out/'S0'/'src').mkdir(parents=True);(out/'S0'/'src'/'a.cj').write_text('old',encoding='utf-8')
  restore_snapshot(out,'S0');self.assertEqual((out/'target'/'src'/'a.cj').read_text(encoding='utf-8'),'old')
if __name__=='__main__':unittest.main()
