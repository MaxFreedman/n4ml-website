export const number = (value: number) => Math.round(value).toLocaleString("en-US");
export const compact = (value: number) => value.toLocaleString("en-US", { notation: "compact", maximumSignificantDigits: 3 });
export const percentText = (odds: number) => (odds > 0 && odds < 0.01 ? "<1%" : odds < 1 && odds > 0.99 ? ">99%" : `${Math.round(odds * 100)}%`);
