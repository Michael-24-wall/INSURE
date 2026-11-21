import { Plus, Trash2 } from "lucide-react";
import { Button, Input, SectionTitle, Select, Textarea } from "../../components/ui";
import { applicationFieldOptions, groupTemplate, selectValue } from "../../lib/applicationWorkflows";
import { titleize } from "../../lib/format";

function FieldControl({ definition, value, onChange, disabled, error, idPrefix }) {
  const shared = {
    id: `${idPrefix}-${definition.key}`,
    label: definition.label,
    hint: definition.help_text,
    error,
    required: definition.required,
    disabled,
  };

  if (definition.type === "boolean") {
    return (
      <Select
        {...shared}
        value={selectValue(value)}
        onChange={(event) => onChange(event.target.value === "" ? "" : event.target.value === "true")}
        options={[
          { value: "true", label: "Yes" },
          { value: "false", label: "No" },
        ]}
        placeholder="Select…"
      />
    );
  }

  if (definition.type === "select") {
    return (
      <Select
        {...shared}
        value={value ?? ""}
        onChange={(event) => onChange(event.target.value)}
        options={applicationFieldOptions(definition)}
        placeholder="Select…"
      />
    );
  }

  if (definition.type === "textarea") {
    return <Textarea {...shared} value={value ?? ""} onChange={(event) => onChange(event.target.value)} />;
  }

  if (["integer", "number"].includes(definition.type)) {
    return (
      <Input
        {...shared}
        type="number"
        step={definition.type === "integer" ? "1" : "any"}
        min={definition.validators?.min}
        max={definition.validators?.max}
        value={value ?? ""}
        onChange={(event) => onChange(event.target.value)}
      />
    );
  }

  return (
    <Input
      {...shared}
      type={definition.type === "date" ? "date" : definition.type === "email" ? "email" : definition.type === "tel" ? "tel" : "text"}
      value={value ?? ""}
      onChange={(event) => onChange(event.target.value)}
    />
  );
}

export default function ApplicationSchemaForm({ schema, value, onChange, disabled = false }) {
  if (!schema) return null;

  function setField(key, nextValue) {
    onChange({ ...value, [key]: nextValue });
  }

  function setGroupField(groupKey, index, fieldKey, nextValue) {
    const items = [...(value[groupKey] || [])];
    items[index] = { ...items[index], [fieldKey]: nextValue };
    onChange({ ...value, [groupKey]: items });
  }

  function addGroupItem(group) {
    const items = [...(value[group.key] || [])];
    if (items.length >= (group.max_items || 20)) return;
    items.push(groupTemplate(group));
    onChange({ ...value, [group.key]: items });
  }

  function removeGroupItem(group, index) {
    const items = [...(value[group.key] || [])];
    items.splice(index, 1);
    onChange({ ...value, [group.key]: items });
  }

  return (
    <div className="space-y-8">
      {(schema.sections || []).map((section) => (
        <section key={section.key}>
          <SectionTitle title={section.label} description={`${section.fields?.length || 0} answers`} />
          <div className="grid gap-4 sm:grid-cols-2">
            {(section.fields || []).map((definition) => (
              <FieldControl
                key={definition.key}
                definition={definition}
                value={value[definition.key]}
                onChange={(nextValue) => setField(definition.key, nextValue)}
                disabled={disabled}
                idPrefix={section.key}
              />
            ))}
          </div>
        </section>
      ))}

      {(schema.repeatable_groups || []).map((group) => {
        const items = value[group.key] || [];
        return (
          <section key={group.key}>
            <SectionTitle
              title={group.label}
              description={`${items.length} of ${group.max_items || 20} entries`}
              action={
                !disabled && items.length < (group.max_items || 20) ? (
                  <Button type="button" size="sm" variant="secondary" icon={Plus} onClick={() => addGroupItem(group)}>
                    Add entry
                  </Button>
                ) : null
              }
            />
            {items.length === 0 ? (
              <p className="rounded-xl border border-dashed border-ink-200 bg-ink-50/60 p-4 text-sm text-ink-500">
                No entries added. The backend will require at least {group.min_items || 0} entries.
              </p>
            ) : (
              <div className="space-y-4">
                {items.map((item, index) => (
                  <div key={`${group.key}-${index}`} className="rounded-2xl border border-ink-100 bg-ink-50/40 p-4">
                    <div className="mb-4 flex items-center justify-between">
                      <p className="text-xs font-bold uppercase tracking-[0.12em] text-ink-500">Entry {index + 1}</p>
                      {!disabled && (
                        <Button
                          type="button"
                          size="sm"
                          variant="danger-soft"
                          icon={Trash2}
                          onClick={() => removeGroupItem(group, index)}
                        >
                          Remove
                        </Button>
                      )}
                    </div>
                    <div className="grid gap-4 sm:grid-cols-2">
                      {(group.fields || []).map((definition) => (
                        <FieldControl
                          key={definition.key}
                          definition={definition}
                          value={item[definition.key]}
                          onChange={(nextValue) => setGroupField(group.key, index, definition.key, nextValue)}
                          disabled={disabled}
                          idPrefix={`${group.key}-${index}`}
                        />
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        );
      })}

      {schema.conditional_rules?.length ? (
        <section className="rounded-xl border border-sky-100 bg-sky-50/60 p-4 text-xs leading-relaxed text-sky-900">
          <p className="font-bold">Conditional requirements</p>
          <p className="mt-1">
            {schema.conditional_rules
              .map((rule) => `${titleize(rule.when?.field || "answer")} requires ${(rule.requires || []).map(titleize).join(", ")}`)
              .join("; ")}
          </p>
        </section>
      ) : null}
    </div>
  );
}
