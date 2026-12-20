import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideZonelessChangeDetection } from '@angular/core';
import { FormControl } from '@angular/forms';
import { provideTranslateService } from '@ngx-translate/core';
import { createPasswordControls } from '@shared/forms/password-form';
import { PasswordFieldComponent } from './password-field.component';

describe('PasswordFieldComponent', () => {
  let fixture: ComponentFixture<PasswordFieldComponent>;
  let control: FormControl<string>;

  const errorElement = () =>
    fixture.nativeElement.querySelector('small.error') as HTMLElement | null;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [PasswordFieldComponent],
      providers: [provideZonelessChangeDetection(), provideTranslateService()],
    }).compileComponents();

    control = createPasswordControls().password;
    fixture = TestBed.createComponent(PasswordFieldComponent);
    fixture.componentRef.setInput('control', control);
    fixture.componentRef.setInput('inputId', 'pw');
    fixture.componentRef.setInput('labelKey', 'AUTH.PASSWORD');
    await fixture.whenStable();
  });

  describe('error message', () => {
    it('is hidden while the control is untouched', async () => {
      control.setValue('short');
      await fixture.whenStable();

      expect(errorElement()).toBeNull();
    });

    it('is shown when a touched control is invalid', async () => {
      control.setValue('short');
      control.markAsTouched();
      await fixture.whenStable();

      expect(errorElement()).not.toBeNull();
    });

    it('is hidden when a touched control is valid', async () => {
      control.setValue('123QWErty!');
      control.markAsTouched();
      await fixture.whenStable();

      expect(errorElement()).toBeNull();
    });
  });
});
