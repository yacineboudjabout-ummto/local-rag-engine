"use client";

import { ChevronDown, EyeOff } from "lucide-react";
import { useState } from "react";
import { useT } from "@/components/providers/i18n";
import { Button } from "@/components/ui/button";
import { Menu, MenuItem } from "@/components/ui/menu";
import { StrategyDot } from "@/components/ui/strategy";
import { STRATEGIES } from "@/lib/strategies";
import type { Scope, Strategy } from "@/types";
import { useConversations } from "./conversations";
import { ScopeMenu } from "./scope-menu";

interface Props {
  first: boolean;
  busy: boolean;
  hasModel: boolean;
  disabled: boolean;
  strategy: Strategy;
  scope?: Scope;
  stored: boolean;
  onStrategy: (strategy: Strategy) => void;
  onScope: (scope?: Scope) => void;
  onAsk: (question: string) => void;
  onStop: () => void;
}

/** The question field. Everything that changes how the question is asked stands below it. */
export function Composer(props: Props) {
  const { first, busy, hasModel, disabled, strategy, scope, stored, onStrategy, onScope, onAsk, onStop } = props;
  const t = useT();
  const { keep, isPrivate, setPrivate } = useConversations();
  const [text, setText] = useState("");
  const submit = () => {
    const question = text.trim();
    if (!question || busy || disabled) return;
    setText("");
    onAsk(question);
  };
  return (
    <form
      data-composer
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <div className="flex items-end gap-2 rounded-md border-[1.5px] border-ink bg-field p-1.5 focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-ink">
        <textarea
          aria-label={t("ask.question")}
          placeholder={t(first || !hasModel ? "ask.placeholder" : "ask.placeholderNext")}
          rows={1}
          maxLength={2000}
          dir="auto"
          autoFocus={first}
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              submit();
            }
          }}
          className="field-sizing-content max-h-48 min-h-9 min-w-0 flex-1 resize-none bg-transparent px-2.5 py-1.5 font-read text-[1.0625rem] leading-snug outline-none placeholder:text-ink-2"
        />
        {busy ? (
          <Button onClick={onStop}>{t("ask.stop")}</Button>
        ) : (
          <Button type="submit" variant="primary" className="px-4 font-bold" disabled={!text.trim() || disabled}>
            {t(hasModel ? "ask.submit" : "ask.search")}
          </Button>
        )}
      </div>
      <div className="mt-1 flex flex-wrap items-center gap-x-1 text-sm">
        <ScopeMenu scope={scope} onChange={onScope} />
        <Menu
          up
          ariaLabel={`${t("strategy.label")}: ${t(`strategy.${strategy}`)}`}
          label={
            <>
              <StrategyDot strategy={strategy} />
              {t(`strategy.${strategy}`)}
              <ChevronDown aria-hidden />
            </>
          }
          className="h-8 px-2 font-normal"
        >
          {(close) =>
            STRATEGIES.map((name) => (
              <MenuItem
                key={name}
                onClick={() => {
                  onStrategy(name);
                  close();
                }}
              >
                <StrategyDot strategy={name} />
                <span className={name === strategy ? "font-bold" : ""}>{t(`strategy.${name}`)}</span>
              </MenuItem>
            ))
          }
        </Menu>
        {keep && hasModel && !stored && (
          <Button
            variant="quiet"
            aria-pressed={isPrivate}
            title={t("talks.privateHint")}
            icon={<EyeOff />}
            className={`h-8 px-2 font-normal ${isPrivate ? "bg-raised font-bold text-ink" : ""}`}
            onClick={() => setPrivate(!isPrivate)}
          >
            {t("talks.private")}
          </Button>
        )}
      </div>
    </form>
  );
}
