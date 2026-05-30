// Wrappers chalk pra padronizar identidade visual no terminal com paleta cósmica.
import chalk from 'chalk';

// Definição da paleta de cores cósmica
export const colors = {
  pinkCosmico: '#FF46A3',       // Destaques principais, botões ativos, pontos de luz.
  roxoOrquidea: '#A636CC',      // Elementos secundários, gradientes de ação.
  purpuraGalactico: '#6A2597',  // Identidade de marca, fundos secundários texturizados.
  magentaSombrio: '#4A154B',    // Sombras coloridas, bordas de overlays.
  azulCosmico: '#0D0B1E',       // Cor de fundo principal de interfaces / painéis.
  pretoAbsoluto: '#05040A',     // Fundo geral da aplicação (Background dark mode).
};

// Instâncias chalk para a paleta
export const pink = chalk.hex(colors.pinkCosmico);
export const orchid = chalk.hex(colors.roxoOrquidea);
export const galactic = chalk.hex(colors.purpuraGalactico);
export const darkMagenta = chalk.hex(colors.magentaSombrio);
export const cosmicBlue = chalk.hex(colors.azulCosmico);

// Wrappers para padronização no terminal
// Usamos o Pink Cósmico para a voz da Aether com um brilho adicional
export const aetherLabel = (): string => `✨ ${pink.bold('Aether')}`;

// Usamos o Roxo Orquídea para a entrada do usuário
export const userPromptSymbol = (): string => orchid.bold('› ');

// Usamos um tom lilás neon luminoso para status do sistema
export const statusDim = (text: string): string => chalk.hex('#D8B4FE')(`[${text}]`);

// Usamos Pink Cósmico para tags de erro
export const errorTag = (code: string): string => pink.bold(`[${code}]`);

// Usamos tons secundários para dicas/instruções
export const hint = (text: string): string => chalk.dim(text);

// Formatação do texto de resposta da Aether para ser luminoso (branco-rosado de alto brilho)
export const aetherText = (text: string): string => chalk.hex('#FF65BD')(text);

// Helper para formatar comandos especiais
export const formatCommand = (cmd: string, desc: string): string =>
  `${pink(cmd.padEnd(20))}${chalk.dim(desc)}`;

// Indicadores do canal de voz (Fase 1)
export const voiceRecording = (): string => pink.bold('🔴 ouvindo...');
export const voiceSpeaking = (): string => orchid.bold('🔊 Aether falando...');
export const voiceEnded = (): string => chalk.dim('🔇 conversa por voz encerrada');
export const voiceHint = (): string =>
  chalk.dim('🎙️  Ctrl+Space (ou :voice) inicia/encerra a conversa por voz — fale à vontade, ela responde sozinha');

// Renderiza um banner ASCII de inicialização em gradiente cósmico
export const showCosmicBanner = (): string => {
  const banner = [
    `    ___          __  __               `,
    `   / _ | ___ ___/ /_/ /  ___  ____ ___`,
    `  / __ |/ -_) __/ __/ _ \\/ _ \\/ __/(_-<`,
    ` /_/ |_|\\__/\\__/\\__/_//_/\\___/_/  /___/`
  ];
  
  // Gradiente do topo (Pink Cósmico) para a base (Roxo Orquídea)
  const colorMap = [
    chalk.hex('#FF46A3'),
    chalk.hex('#EB42BC'),
    chalk.hex('#C73BD4'),
    chalk.hex('#a50eb2')
  ];

  return banner.map((line, idx) => colorMap[idx]!(line)).join('\n') + '\n';
};
