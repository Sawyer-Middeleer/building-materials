import type { ReactNode } from "react";

export interface SwitcherOption {
  value: string;
  label: string;
}

interface CatalogSwitcherProps {
  label: string;
  value: string;
  options: SwitcherOption[];
  onChange: (value: string) => void;
  secondary?: {
    label: string;
    value: string;
    options: SwitcherOption[];
    onChange: (value: string) => void;
  };
  footer?: ReactNode;
}

export function CatalogSwitcher({
  label,
  value,
  options,
  onChange,
  secondary,
  footer,
}: CatalogSwitcherProps) {
  if (options.length === 0) return null;

  return (
    <div className="sku-strip">
      <div className={secondary && secondary.options.length > 0 ? "selector-grid" : undefined}>
        <div>
          <div className="sku-strip-head">
            <span>{label}</span>
          </div>
          <select
            className="sku-select"
            value={value}
            onChange={(e) => onChange(e.target.value)}
          >
            {options.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        {secondary && secondary.options.length > 0 && (
          <div>
            <div className="sku-strip-head">
              <span>{secondary.label}</span>
            </div>
            <select
              className="sku-select"
              value={secondary.value}
              onChange={(e) => secondary.onChange(e.target.value)}
            >
              {secondary.options.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>
      {footer}
    </div>
  );
}
