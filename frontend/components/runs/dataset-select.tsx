import { useT } from "@/components/providers/i18n";
import { SelectField } from "@/components/ui/fields";
import type { DatasetInfo } from "@/types";

export const DEFAULT_DATASET = "nimbus_handbook";

interface Props {
  datasets: DatasetInfo[];
  value: string;
  onChange: (key: string) => void;
}

/** Files that cannot be used stay visible, so it is clear why one is missing. */
export function DatasetSelect({ datasets, value, onChange }: Props) {
  const t = useT();
  const problem = datasets.find((dataset) => dataset.problem);
  return (
    <div className="w-72 max-w-full">
      <SelectField
        label={t("questions.set")}
        value={value}
        onChange={onChange}
        hint={problem && `${problem.key}.json: ${problem.problem}`}
        options={datasets.map((dataset) => ({
          value: dataset.key,
          label: dataset.problem
            ? t("runs.unusable", { name: dataset.key })
            : `${dataset.name}, ${t("count.questions", { count: dataset.questions })}`,
          disabled: Boolean(dataset.problem),
        }))}
      />
    </div>
  );
}
