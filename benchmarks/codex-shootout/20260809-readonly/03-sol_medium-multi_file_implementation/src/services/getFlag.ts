import { FeatureAdapter } from "../ports/featureAdapter";
export async function getFlag(adapter: FeatureAdapter, name: string) { return adapter.read(name); }
