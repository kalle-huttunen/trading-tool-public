export type TickerQuarantine = {
  id: number;
  strategy_name: string;
  ticker: string;
  started_at: string;
  expires_at: string;
  source: "news" | "operator";
  reason: string;
  news_event_id: string | null;
};

export type QuarantineListResponse = {
  items: TickerQuarantine[];
};
