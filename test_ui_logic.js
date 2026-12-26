// Optional offline Node.js test. It validates JS data logic; not a real DOM/render test.
const fs=require("fs"),vm=require("vm"),assert=require("assert"),path=require("path");
let html=fs.readFileSync(path.join(__dirname,"ui","index.html"),"utf8");
let source=html.match(/<script>([\s\S]*?)<\/script>/)[1];
function fake(){
  return {dataset:{},style:{},textContent:"",innerHTML:"",value:"1",disabled:false,
    className:"",clientWidth:0,clientHeight:0,addEventListener(){},appendChild(){},append(){},
    querySelectorAll(){return []},querySelector(){return fake()},remove(){},focus(){},
    classList:{add(){},remove(){},toggle(){}}
  };
}
let elements=new Map(),doc={getElementById(id){if(!elements.has(id))elements.set(id,fake());return elements.get(id)},querySelectorAll(){return []},addEventListener(){},createElement(){return fake()},body:fake()};
let sandbox={document:doc,URLSearchParams,location:{search:"",protocol:"file:"},performance:{now:()=>0},Date,Number,Math,Array,console,setInterval:()=>1,clearInterval(){},setTimeout(){},clearTimeout(){},window:{addEventListener(){}},confirm:()=>true};
vm.createContext(sandbox);
vm.runInContext(source,sandbox);
function run(code){return vm.runInContext(code,sandbox)}
assert.strictEqual(run("maps.length"),10);
assert.strictEqual(run("active().values.flat().length"),200);
assert.strictEqual(run("canEdit()"),true);
run('selection={r1:2,r2:3,c1:1,c2:2};$("step").value="2";edit("plus")');
assert.strictEqual(run("countChanges(active())"),4);
assert.strictEqual(run("undoStack.length"),1);
run('$("undo").onclick()');
assert.strictEqual(run("countChanges(active())"),0);
run("mode='hardware';phase='live'");
assert.strictEqual(run("canEdit()"),false);
assert.strictEqual(run("Object.keys(profileDefs).length"),2);
assert.strictEqual(run("nearest([20,30,40],38)"),2);
assert.strictEqual(run("historyData.length"),1);
console.log("PASS: map count, shape, range selection, editing, undo, hardware edit lock, candidate definitions, demo sample");
