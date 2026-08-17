import { FeatureAdapter } from "../ports/featureAdapter";
export class MemoryFeatureAdapter implements FeatureAdapter { async read(name: string) { return name === "new-dashboard"; } }
