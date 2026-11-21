"use client";

import { Check } from "lucide-react";
import { useTranslations } from "next-intl";
import { Badge } from "@/components/ui/badge";

export function ClipPublishedBadge() {
  const t = useTranslations("social.postStatus");

  return (
    <Badge className="rounded-full bg-emerald-500/10 text-[11px] text-emerald-700 dark:text-emerald-400">
      <Check aria-hidden="true" />
      {t("published")}
    </Badge>
  );
}
