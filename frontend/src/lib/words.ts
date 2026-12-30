// What the server says in codes, in the words of the reader.

export const CATEGORY_NAMES: Record<string, string> = {
  SALARY: "工资",
  SALES: "销售收入",
  GRANTS: "资助与捐赠",
  INTEREST: "利息收入",
  INVESTMENT_INCOME: "投资收益",
  REFUND: "退款",
  OTHER_INCOME: "其他收入",
  DINING: "餐饮",
  GROCERIES: "日用食品",
  TRANSPORT: "交通",
  HOUSING: "住房",
  UTILITIES: "水电网",
  SHOPPING: "购物",
  HEALTHCARE: "医疗",
  ENTERTAINMENT: "娱乐",
  TRAVEL: "旅行",
  EDUCATION: "教育",
  INSURANCE: "保险",
  FEES: "手续费",
  MEMBERSHIP: "会费",
  OFFICE: "办公与服务",
  CUSTOMER_RETURNS: "退回客户款",
  INTEREST_EXPENSE: "利息支出",
  INCOME_TAX: "所得税",
  OTHER_EXPENSE: "其他支出",
  TRANSFER: "账户间转账",
  CARD_REPAYMENT: "还信用卡",
  LOAN_PRINCIPAL: "贷款本金",
  INVESTMENT_TRADE: "投资买卖",
  CASH_WITHDRAWAL: "取现",
  TO_CONFIRM: "待确认",
};

export const categoryName = (code: string) => CATEGORY_NAMES[code] ?? code;

export const HOW_NAMES: Record<string, string> = {
  typed: "手工录入",
  person: "你定的",
  payer: "按你对收款方的判断",
  transfer: "两边账户对上的",
  model: "模型判断",
  balance: "由账单余额推出",
  "": "还没人说过",
};

export const ASPECT_NAMES: Record<string, string> = {
  category: "改科目",
  split: "拆分",
  void: "废弃",
  alone: "移出单算",
  amount: "改金额",
  day: "改日期",
  tag: "打标签",
  pair: "对账单",
};

/** Why a note is counted nowhere until the person answers. */
export const WAITING_NAMES: Record<string, string> = {
  covered: "这天的账单已经列出了全部进出，里面没有对上的一笔，所以这条记录暂不计入。",
  alike: "账单里有一笔很像它，你确认之前这条记录暂不计入。",
};

/** `2026-01-05` as `1月5日`, with the year when it is not this one. */
export function chineseDay(value: string, now = new Date()): string {
  const [year, month, day] = value.split("-").map(Number);
  return `${year === now.getFullYear() ? "" : `${year}年`}${month}月${day}日`;
}

export function chineseMonth(value: string): string {
  const [year, month] = value.split("-").map(Number);
  return `${year}年${month}月`;
}
