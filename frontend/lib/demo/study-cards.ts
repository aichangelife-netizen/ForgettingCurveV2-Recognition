export type DemoStudyCard = {
  id: string;
  sourceText: string;
  canonicalTargetText: string;
};

export const demoStudyCards: DemoStudyCard[] = [
  {
    id: "card_1",
    sourceText: "책",
    canonicalTargetText: "book",
  },
  {
    id: "card_2",
    sourceText: "물",
    canonicalTargetText: "water",
  },
  {
    id: "card_3",
    sourceText: "시간",
    canonicalTargetText: "time",
  },
];
