import type { SocialPlatform, PublishStatus } from "@/types/project";

// Platform keys mirror backend render.PLATFORM_SPECS.
export const PLATFORMS: { key: SocialPlatform; label: string; short: string }[] = [
  { key: "instagram_reels", label: "Instagram Reels", short: "IG" },
  { key: "tiktok", label: "TikTok", short: "TT" },
  { key: "youtube_shorts", label: "YouTube Shorts", short: "YT" },
  { key: "twitter", label: "X / Twitter", short: "X" },
];

export const PLATFORM_LABEL: Record<string, string> = Object.fromEntries(
  PLATFORMS.map((p) => [p.key, p.label]),
);

// Status → accent token (from globals.css), used for chips and dots.
export const STATUS_COLOR: Record<PublishStatus, string> = {
  scheduled: "var(--accent-blue)",
  publishing: "var(--accent-amber)",
  published: "var(--accent-teal)",
  failed: "var(--destructive)",
  canceled: "var(--text-muted)",
};

export const STATUS_LABEL: Record<PublishStatus, string> = {
  scheduled: "Scheduled",
  publishing: "Publishing…",
  published: "Published",
  failed: "Failed",
  canceled: "Canceled",
};
