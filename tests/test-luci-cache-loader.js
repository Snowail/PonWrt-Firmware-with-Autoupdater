/* Exercise the pinned upstream LuCI initializer and module URL expression. */
const fs = require('fs');
const assert = require('assert');
const vm = require('vm');
const [loaderFile, headerFile, manifestFile] = process.argv.slice(2);
const loader = fs.readFileSync(loaderFile, 'utf8');
const header = fs.readFileSync(headerFile, 'utf8');
const manifest = JSON.parse(fs.readFileSync(manifestFile, 'utf8'));
const token = manifest.generation;
const timestamp = '1797942756';
const initMatch = loader.match(/document\.querySelectorAll\('script\[src\*="\/luci\.js"\]'\)\.forEach\(s => \{[\s\S]+?\n\t\t\t\}\);/);
const resourceMatch = loader.match(/url = '%s\/%s\.js%s'\.format\(env\.base_url,[^\n]+;/);
assert(initMatch && resourceMatch, 'Pinned LuCI loader anchors changed');
const tagMatch = header.match(/<script src="([^"]+\/luci\.js\?v=[^"]+)"><\/script>/);
assert(tagMatch, 'Missing real script tag');
const src = tagMatch[1].replace('{{ resource }}', '/luci-static/resources').replace('{{ pkgs_update_time }}', timestamp);
assert(src.endsWith('?v='+token+'-'+timestamp));
function verifyURL(scriptURL, expectedGeneration) {
  const context = vm.createContext({
    document: {querySelectorAll:() => [{getAttribute:()=>scriptURL}]},
    setenv: {}
  });
  vm.runInContext(initMatch[0],context);
  assert.strictEqual(context.setenv.resource_version,expectedGeneration+'-'+timestamp);
  context.env=context.setenv;
  vm.runInContext("String.prototype.format=function(...values){ let i=0;return this.replace(/%s/g,()=>values[i++]); };",context);
  const urls=[];
  for(const name of ['view.network.interfaces','view.system.flash','view.package-manager','ponwrt.notice','ui','rpc','form']){
    context.name=name;context.url=null;
    vm.runInContext(resourceMatch[0],context);
    assert.strictEqual(context.url,'/luci-static/resources/'+name.replace(/\./g,'/')+'.js?v='+expectedGeneration+'-'+timestamp);
    urls.push(context.url);
  }
  return urls;
}
const now=verifyURL(src,token);
const other=token.slice(0,-1)+(token.endsWith('0')?'1':'0');
const later=verifyURL(src.replace(token,other),other);
for(let i=0;i<now.length;i++) assert.notStrictEqual(now[i],later[i]);
assert(!src.includes('PKG_VERSION'));
assert(!src.includes('?v=-'));
console.log('PASS pinned LuCI runtime header and all module URLs share new content generation; identical APK timestamp no longer reuses stale cache.');
