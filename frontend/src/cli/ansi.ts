// Wrappers chalk pra padronizar identidade visual no terminal.
// Magenta = voz da Aether. Ciano = entrada do Belloti. Dim = status. Vermelho = erro.

import chalk from 'chalk';

export const aetherLabel = (): string => chalk.magenta.bold('Aether');
export const userPromptSymbol = (): string => chalk.cyan.bold('› ');
export const statusDim = (text: string): string => chalk.dim(`[${text}]`);
export const errorTag = (code: string): string => chalk.red.bold(`[${code}]`);
export const hint = (text: string): string => chalk.dim(text);
