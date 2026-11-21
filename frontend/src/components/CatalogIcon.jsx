import {
  Building2,
  Car,
  HeartPulse,
  House,
  Layers,
  Plane,
  Scale,
  Ship,
  ShieldPlus,
  Users,
  Wheat,
} from "lucide-react";

const icons = {
  Building2,
  Car,
  HeartPulse,
  House,
  Layers,
  Plane,
  Scale,
  Ship,
  ShieldPlus,
  Users,
  Wheat,
};

export function CatalogIcon({ name, className = "h-5 w-5" }) {
  const Icon = icons[name] || Layers;
  return <Icon className={className} />;
}
