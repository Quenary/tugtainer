import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { toObservable, toSignal } from '@angular/core/rxjs-interop';
import { FormControl, ReactiveFormsModule } from '@angular/forms';
import { TranslatePipe } from '@ngx-translate/core';
import { AutoFocus } from '@openng/optimus-ui/autofocus';
import { Divider } from '@openng/optimus-ui/divider';
import { IftaLabel } from '@openng/optimus-ui/iftalabel';
import { Password } from '@openng/optimus-ui/password';
import { map, startWith, switchMap } from 'rxjs';

@Component({
  selector: 'app-password-field',
  imports: [
    TranslatePipe,
    ReactiveFormsModule,
    Password,
    IftaLabel,
    Divider,
    AutoFocus,
  ],
  templateUrl: './password-field.component.html',
  styleUrl: './password-field.component.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class PasswordFieldComponent {
  public readonly control = input.required<FormControl<string>>();
  public readonly inputId = input.required<string>();
  public readonly labelKey = input.required<string>();
  public readonly autocomplete = input<string>('new-password');
  public readonly autoFocus = input<boolean>(false);
  public readonly invalid = input<boolean>(false);

  /** Re-evaluates on every control event, including touched changes. */
  protected readonly showError = toSignal(
    toObservable(this.control).pipe(
      switchMap((control) =>
        control.events.pipe(
          startWith(null),
          map(() => control.invalid && control.touched),
        ),
      ),
    ),
    { initialValue: false },
  );
}
