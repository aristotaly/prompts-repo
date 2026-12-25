import { CARD_COLORS, type CardColor } from "@/types/library";

interface ColorPickerProps {
  value: CardColor;
  onChange: (color: CardColor) => void;
}

export default function ColorPicker({ value, onChange }: ColorPickerProps) {
  return (
    <div className="color-picker" role="group" aria-label="Card color">
      {CARD_COLORS.map((color) => (
        <button
          key={color}
          type="button"
          className={`color-swatch color-${color}`}
          style={{ backgroundColor: `var(--tint-${color})` }}
          aria-label={`Color ${color}`}
          aria-pressed={value === color}
          onClick={() => onChange(color)}
        />
      ))}
    </div>
  );
}
