export interface FeatureAdapter { read(name: string): Promise<boolean>; }
