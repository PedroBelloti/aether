// Camada de display do REPL. Sem lógica de negócio: só escreve no stdout.

import { aetherLabel, aetherText, errorTag, hint, statusDim } from 'cli/ansi';
import type { AetherResponse, AetherStatus, SystemError } from 'shared/types';

export interface IFormatter {
  display(response: AetherResponse): void;
  showStatus(status: AetherStatus): void;
  displayError(error: SystemError): void;
  displaySystem(text: string): void;
}

export class ConsoleFormatter implements IFormatter {
  display(response: AetherResponse): void {
    process.stdout.write(`${aetherLabel()}: ${aetherText(response.text)}\n`);
  }

  showStatus(status: AetherStatus): void {
    // Slice 0 imprime status como linha — futuro pode virar spinner.
    if (status.status === 'idle') return;
    process.stdout.write(`${statusDim(status.status)}\n`);
  }

  displayError(error: SystemError): void {
    process.stdout.write(`${errorTag(error.code)} ${error.message}\n`);
  }

  displaySystem(text: string): void {
    process.stdout.write(`${hint(text)}\n`);
  }
}
