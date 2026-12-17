// 連接點 * 的固定說明與範例（任務 P8-28 第 5～7 點）。純文字與常數，Node 即可測試。
// 範例為公開的代表重複單元（D75）；點範例只把文字填進輸入框，不直接加入配方。

export interface StarExample {
  name: string;
  smiles: string;
}

export const STAR_EXAMPLES: readonly StarExample[] = [
  { name: '聚乙烯', smiles: '*CC*' },
  { name: '聚苯乙烯', smiles: '*CC(*)c1ccccc1' },
  { name: '聚甲基丙烯酸甲酯', smiles: '*CC(*)(C)C(=O)OC' },
];

export const STAR_HELP = '聚合物請輸入重複單元，兩端各放一個 *（連接點，代表接到相鄰的單元）';
export const STAR_UNIT_HELP = '每個單元都是一個重複單元，兩端各一個 *';
export const STAR_FIGURE_NOTE = '* ＝ 重複單元的連接點';
