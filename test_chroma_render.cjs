
const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const context = vm.createContext({
  esc: String,
  state: {tab: "chroma", _renderSeq: 1},
  document: {getElementById: () => null},
  setTimeout, clearTimeout,
});
const source = fs.readFileSync("web_ui/chroma.js", "utf8");
vm.runInContext(source, context);
(async () => {
  await vm.runInContext(`(async () => {
    const verify = (test, message) => { if (!test) throw new Error(message); };
    const cards = html => [...html.matchAll(/data-chroma-card="(\\d+)"/g)].map(m => Number(m[1]));
    const make = i => ({baseSkinId:i, championId:i, championName:"英雄"+i, baseSkinName:"皮肤"+i,
      tilePath:"/lol-game-data/assets/skin"+i+".jpg", ownedBaseSkin:true, ownedChampion:true,
      buyable2kCount:1, totalChromas:1, chromas:[{id:1000+i,name:"炫彩"+i,colorGroup:"blue",buyable:true,ipPrice:2000}]});
    const rows = Array.from({length:120}, (_,i)=>make(i+1));
    chromaState.data = {skins:rows, lootOpportunities:rows, wallet:{}, summary:{}, emporiumOpen:true};
    _rebuildChromaIndexes(chromaState.data);
    const calls = [];
    globalThis.api = () => ({chroma_purchase_status: async () => { calls.push("status"); return {running:false}; }});
    const first=cards(_renderChromaGridHtml());
    verify(first.length===24 && first[0]===1, "first render built "+first.length+" of 120 cards");
    globalThis.renderTab=()=>{};
    setChromaPage(2);
    verify(cards(_renderChromaGridHtml()).join()===rows.slice(24,48).map(x=>x.baseSkinId).join(),"page 2 with no overlap");
    onChromaSearchInput("皮肤120");
    verify(cards(_renderChromaGridHtml()).join()==="120" && chromaState.page===1,"search full dataset and reset page");
    onChromaSearchInput("");
    verify(cards(_renderLootGridHtml()).length===24,"loot tab is bounded");
    setChromaPage(2);
    setChromaColorFilter("blue");
    verify(chromaState.page===1,"filters reset page");
    const box={innerHTML:""};
    await renderChromaStore(box,1);
    await renderChromaStore(box,1);
    verify(calls.join()==="status","unrelated redraws should not repeat purchase status");

    resetChromaStoreState();
    const item=(id)=>({id,name:"订单"+id,baseSkinId:1,price:2000});
    const bought=item(1), failed=item(2);
    const freshData=(owned,balance)=>({ok:true, wallet:{blueEssence:balance}, summary:{},
      skins:[{baseSkinId:1,ownedBaseSkin:true,ownedChampion:true,buyable2kCount:owned?1:2,ownedCount:owned?1:0,
        chromas:[{...bought,owned,buyable:!owned,ipPrice:2000},{...failed,owned:false,buyable:true,ipPrice:2000}]}]});
    chromaState.data=freshData(false,6000);
    _rebuildChromaIndexes(chromaState.data);
    chromaState.cart.set(1,bought);
    chromaState.cart.set(2,failed);
    const purchaseCalls=[];
    let scanCount=0;
    globalThis.showToast=()=>{};
    globalThis.api=()=>({
      chroma_start_purchase: async(items)=>{
        purchaseCalls.push(items.map(x=>x.id));
        return {ok:true,status:{running:false,succeeded:1,failed:1,skipped:0,balance:4000,results:[
          {id:1,status:"ok",name:"模拟成功"},{id:2,status:"fail",name:"模拟失败",detail:"模拟失败原因"}]}};
      },
      chroma_purchase_status:async()=>{throw new Error("already terminal");},
      chroma_scan:async(force)=>{verify(force,"settlement must force fresh scan");scanCount++;
        return scanCount===1 ? freshData(false,6000) : freshData(true,4000);}
    });
    chromaState.confirmOpen=true;
    await Promise.all([confirmChromaPurchase(),confirmChromaPurchase()]);
    verify(purchaseCalls.length===1,"purchase double submit got through");
    verify(chromaState.cart.has(2) && !chromaState.cart.has(1),"failed item must survive; bought item must leave cart");
    verify(chromaState.lastReceipt.results.length===2,"terminal results missing");
    verify(!chromaState._chromaIndex.get(1).chroma.buyable,"stale inventory resurrected purchase");
    verify(chromaState.needsOrderRefresh,"unconfirmed inventory must hold checkout");
    await loadChromaStore(true);
    verify(!chromaState.needsOrderRefresh && chromaState.data.wallet.blueEssence===4000,"fresh inventory and balance failed to settle");
    verify(chromaState.cart.has(2),"manual refresh lost eligible failed item");

    const cls=new Set();
    const attrs=new Map();
    const model={complete:false,naturalWidth:0,getAttribute:k=>attrs.get(k),setAttribute:(k,v)=>attrs.set(k,v),removeAttribute:k=>attrs.delete(k)};
    const stage={classList:{add:k=>cls.add(k),remove:k=>cls.delete(k),toggle:(k,v)=>v?cls.add(k):cls.delete(k)}};
    const caption={innerHTML:""};
    const card={querySelector:(sel)=>sel===".chroma-stage"?stage:sel===".chroma-stage-model"?model:caption};
    document.querySelector=()=>card;
    chromaState._chromaIndex.set(2,{chroma:{name:"测试预览",chromaPath:"/lol-game-data/assets/mock.png"}});
    previewCardChroma(1,2);
    verify(!cls.has("has-model"),"hover hid splash before an image loaded");
    model.onerror();
    verify(!cls.has("has-model")&&caption.innerHTML.includes("预览图暂不可用"),"broken preview needs fallback");
    previewCardChroma(1,2);
    model.onload();
    verify(cls.has("has-model"),"successful image never appeared");
    restoreCardPreview(1);
    verify(!cls.has("has-model"),"old image stays on mouse leave");
    const priorScans=scanCount;
    chromaState.job={running:true};
    await _finishChromaJob({running:false,succeeded:0,failed:1,results:[{id:2,status:"fail",name:"失败"}]});
    verify(scanCount===priorScans&&!chromaState.loading,"failed purchase started a full catalog refresh");
    verify(chromaState.needsOrderRefresh,"failed purchase should require explicit verification");
  })()`, context);
  console.log("120-skin regression: both grids capped; page 2, whole-catalog search, state reset and deduplicated status verified");
})().catch(err => {console.error(err);process.exitCode=1;});
