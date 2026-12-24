import wasmUrl from '@rdkit/rdkit/RDKit_minimal.wasm?url';
import { getRDKit } from '../core/rdkit/loader';
import { mapAtomsBetween } from '../core/crosslink/atomMap';
import { drawMarkedStructure, reactiveAtomsOf } from '../core/crosslink/draw';
import { bundledTexts, loadTables } from '../core/data/load';
import { averageMolecularWeight } from '../core/formulation/molecularWeight';
import { anyHasCarboxylicAcid } from '../core/polymer/acidSolubility';
import { analyzePolymerUnits } from '../core/polymer/copolymer';
import { capRepeatUnit } from '../core/polymer/unitFragment';
import { assembleCopolymerUnits, mapUnitAtoms } from '../core/polymer/unitAssembly';
import { validateStructure } from '../core/structure/validate';
import { isChemRequest, type ChemRequest, type ChemResponse } from './protocol';

// 由 Vite 產生包含部署 base 的資源網址，避免相對於 Worker 腳本尋找 WASM。
// getRDKit() 是單例，只初始化一次。
const loadRDKit = () =>
  getRDKit({ locateFile: (file, prefix) => (file.endsWith('.wasm') ? wasmUrl : prefix + file) });

const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

const tables = () => {
  const { tables: loaded } = loadTables(bundledTexts);
  return { functionalGroups: loaded.functionalGroups.rows, reactionRules: loaded.reactionRules.rows };
};

async function handle(request: ChemRequest): Promise<ChemResponse> {
  if (request.type === 'status') {
    try {
      const rdkit = await loadRDKit();
      return { type: 'status', id: request.id, ready: true, version: rdkit.version() };
    } catch (e) {
      return { type: 'status', id: request.id, ready: false, error: message(e) };
    }
  }
  if (request.type === 'weight') {
    try {
      const rdkit = await loadRDKit();
      return { type: 'weight', id: request.id, ok: true, weight: averageMolecularWeight(rdkit, request.smiles) };
    } catch (e) {
      return { type: 'weight', id: request.id, ok: false, error: message(e) };
    }
  }
  if (request.type === 'carboxylicAcid') {
    try {
      const rdkit = await loadRDKit();
      return { type: 'carboxylicAcid', id: request.id, ok: true, has: anyHasCarboxylicAcid(rdkit, request.smiles) };
    } catch (e) {
      return { type: 'carboxylicAcid', id: request.id, ok: false, error: message(e) };
    }
  }
  if (request.type === 'repeatUnit') {
    try {
      const rdkit = await loadRDKit();
      return { type: 'repeatUnit', id: request.id, ok: true, analysis: analyzePolymerUnits(rdkit, request.smiles, { units: request.units, fractionBasis: request.fractionBasis, endGroups: request.endGroups }) };
    } catch (e) {
      return { type: 'repeatUnit', id: request.id, ok: false, error: message(e) };
    }
  }
  if (request.type === 'crosslinkDraw') {
    try {
      const rdkit = await loadRDKit();
      const result = request.result;
      const svgs: Record<string, string> = {};
      for (const analysis of result.components) {
        // 任務 P8-46：認得但尚未計入的反應基團用淡灰色標出（主結構、共聚物各單元、端基）
        const motifs = result.reactiveMotifs?.find((m) => m.componentId === analysis.id)?.motifs ?? [];
        const isCopolymer = (analysis.units?.length ?? 0) > 1;
        const softMain = isCopolymer ? [] : [...new Set(motifs.flatMap((m) => m.sites.flat()))]; // 共聚物的位點是第一種單元的，不在整條 SMILES 的原子編號上；改畫各單元
        const softUnit = (k: number) => [...new Set(motifs.flatMap((m) => (m.unitSites?.[k] ?? []).flat()))];
        const softEnd = (k: number) => [...new Set(motifs.flatMap((m) => (m.endSites?.[k] ?? []).flat()))];
        const marked = result.markedAtoms[analysis.id] ?? (motifs.length > 0 ? [] : undefined);
        if (!marked) continue; // 不參與反應、也沒有尚未計入的反應基團的成分不畫
        // 小分子有使用者畫的 Molfile 時改畫 Molfile，並把引擎的 SMILES 原子編號換成 Molfile 的編號（與分子工具 3D 畫面一致）；對應不到就畫 SMILES
        const display = analysis.isPolymer ? undefined : request.displaySources?.[analysis.id];
        const displayMarked = display ? mapAtomsBetween(rdkit, analysis.source, display, marked) : null;
        const displaySoft = display && softMain.length > 0 ? mapAtomsBetween(rdkit, analysis.source, display, softMain) : null;
        const svg = display && displayMarked
          ? drawMarkedStructure(rdkit, display, displayMarked, { color: request.color, soft: displaySoft ?? [] })
          : drawMarkedStructure(rdkit, analysis.source, marked, { color: request.color, soft: softMain });
        if (svg) svgs[analysis.id] = svg;
        // 共聚物：第二種以後的單元各畫一張，鍵為「成分編號#單元序號」（序號從 1 起算，第 0 種用成分編號）
        // 聚合物端基（任務 022）：有反應原子的端基各畫一張，鍵為「成分編號@end1／@end2」
        const perEnd = result.markedEndAtoms[analysis.id] ?? (analysis.ends ? analysis.ends.map(() => [] as number[] | null) : undefined);
        if (perEnd && analysis.ends) {
          perEnd.forEach((atoms, k) => {
            const end = analysis.ends?.[k];
            if (!atoms || !end || (atoms.length === 0 && softEnd(k).length === 0)) return;
            const endSvg = drawMarkedStructure(rdkit, end.smiles, atoms, { color: request.color, width: 240, height: 180, soft: softEnd(k) });
            if (endSvg) svgs[`${analysis.id}@end${k + 1}`] = endSvg;
          });
        }
        const perUnit = result.markedUnitAtoms[analysis.id] ?? (isCopolymer && analysis.units ? analysis.units.map(() => [] as number[]) : undefined);
        if (perUnit && analysis.units) {
          for (let k = 1; k < analysis.units.length; k++) {
            const unitSvg = drawMarkedStructure(rdkit, analysis.units[k].smiles, perUnit[k] ?? [], { color: request.color, soft: softUnit(k) });
            if (unitSvg) svgs[`${analysis.id}#${k}`] = unitSvg;
          }
          if (isCopolymer && analysis.units[0] && perUnit[0]) {
            const first = drawMarkedStructure(rdkit, analysis.units[0].smiles, perUnit[0], { color: request.color, soft: softUnit(0) });
            if (first) svgs[analysis.id] = first;
          }
        }
      }
      return { type: 'crosslinkDraw', id: request.id, ok: true, svgs };
    } catch (e) {
      return { type: 'crosslinkDraw', id: request.id, ok: false, error: message(e) };
    }
  }
  if (request.type === 'draw') {
    try {
      const rdkit = await loadRDKit();
      let marked: number[] = [];
      if (request.mark) {
        const t = tables();
        marked = reactiveAtomsOf(rdkit, request.source, t.functionalGroups, t.reactionRules, request.polymer, request.groupIds ? new Set(request.groupIds) : null);
      }
      const svg = drawMarkedStructure(rdkit, request.source, marked, { color: request.color, width: request.width, height: request.height });
      return { type: 'draw', id: request.id, ok: true, svg, marked: marked.length };
    } catch (e) {
      return { type: 'draw', id: request.id, ok: false, error: message(e) };
    }
  }
  if (request.type === 'unitFragment') {
    try {
      const rdkit = await loadRDKit();
      const capped = capRepeatUnit(rdkit, request.smiles);
      if (!capped.ok) return { type: 'unitFragment', id: request.id, ok: true, fragment: null, message: capped.message, reactiveAtoms: [] };
      const t = tables();
      // 反應原子以原單元計算並排除連接點，與 2D 單元圖相同；封端不改變原子順序，所以編號直接適用於 3D
      const reactiveAtoms = reactiveAtomsOf(rdkit, request.smiles, t.functionalGroups, t.reactionRules, true, request.groupIds ? new Set(request.groupIds) : null);
      return { type: 'unitFragment', id: request.id, ok: true, fragment: capped.fragment, message: '', reactiveAtoms };
    } catch (e) {
      return { type: 'unitFragment', id: request.id, ok: false, error: message(e) };
    }
  }
  if (request.type === 'copolymerAssembly') {
    try {
      const rdkit = await loadRDKit();
      const built = assembleCopolymerUnits(rdkit, request.units);
      if (!built.ok) return { type: 'copolymerAssembly', id: request.id, ok: true, assembly: null, message: built.message, where: built.where, reactiveAtoms: [] };
      const t = tables();
      // 反應原子以各原單元計算並排除連接點（與 2D 單元圖相同），再對應到組裝後的編號
      const groups = request.groupIds ? new Set(request.groupIds) : null;
      const reactive = new Set<number>();
      request.units.forEach((smiles, u) => {
        const atoms = reactiveAtomsOf(rdkit, smiles, t.functionalGroups, t.reactionRules, true, groups);
        for (const i of mapUnitAtoms(built.assembly, u, atoms)) reactive.add(i);
      });
      return { type: 'copolymerAssembly', id: request.id, ok: true, assembly: built.assembly, message: '', where: null, reactiveAtoms: [...reactive].sort((a, b) => a - b) };
    } catch (e) {
      return { type: 'copolymerAssembly', id: request.id, ok: false, error: message(e) };
    }
  }
  if (request.type === 'reactiveAtoms') {
    try {
      const rdkit = await loadRDKit();
      const t = tables();
      return { type: 'reactiveAtoms', id: request.id, ok: true, atoms: reactiveAtomsOf(rdkit, request.source, t.functionalGroups, t.reactionRules, false, request.groupIds ? new Set(request.groupIds) : null) };
    } catch (e) {
      return { type: 'reactiveAtoms', id: request.id, ok: false, error: message(e) };
    }
  }
  try {
    const rdkit = await loadRDKit();
    return { type: 'validate', id: request.id, ok: true, result: validateStructure(rdkit, request.input) };
  } catch (e) {
    return { type: 'validate', id: request.id, ok: false, error: message(e) };
  }
}

self.addEventListener('message', (event: MessageEvent<unknown>) => {
  const request = event.data;
  if (!isChemRequest(request)) return;
  void handle(request).then((response) => self.postMessage(response));
});
