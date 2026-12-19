from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError


User = get_user_model()


class StaffCreateForm(forms.ModelForm):
    password1 = forms.CharField(
        label="Password",
        widget=forms.PasswordInput,
    )
    password2 = forms.CharField(
        label="Confirm password",
        widget=forms.PasswordInput,
    )

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email"]

    def clean_password2(self):
        password1 = self.cleaned_data.get("password1")
        password2 = self.cleaned_data.get("password2")

        if password1 and password2 and password1 != password2:
            raise ValidationError("The passwords do not match.")

        return password2

    def clean_password1(self):
        password = self.cleaned_data.get("password1")
        if password:
            validate_password(password)
        return password

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Roles.STAFF
        user.is_staff = False
        user.is_superuser = False
        user.set_password(self.cleaned_data["password1"])

        if commit:
            user.save()

        return user


class StaffDetailsForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email"]


class CredentialChangeForm(forms.Form):
    new_username = forms.CharField(
        max_length=150,
        required=False,
        label="New username",
    )
    new_password1 = forms.CharField(
        required=False,
        label="New password",
        widget=forms.PasswordInput,
    )
    new_password2 = forms.CharField(
        required=False,
        label="Confirm new password",
        widget=forms.PasswordInput,
    )
    admin_password = forms.CharField(
        required=True,
        label="Current Admin password",
        widget=forms.PasswordInput,
    )

    def __init__(self, *args, target_user, admin_user, **kwargs):
        self.target_user = target_user
        self.admin_user = admin_user
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned_data = super().clean()

        username = cleaned_data.get("new_username", "").strip()
        password1 = cleaned_data.get("new_password1")
        password2 = cleaned_data.get("new_password2")
        admin_password = cleaned_data.get("admin_password")

        if not username and not password1 and not password2:
            raise ValidationError(
                "Enter a new username or a new password."
            )

        if username:
            if User.objects.exclude(pk=self.target_user.pk).filter(
                username__iexact=username
            ).exists():
                self.add_error(
                    "new_username",
                    "This username is already in use.",
                )

        if password1 or password2:
            if not password1:
                self.add_error(
                    "new_password1",
                    "Enter the new password.",
                )
            elif password1 != password2:
                self.add_error(
                    "new_password2",
                    "The passwords do not match.",
                )
            else:
                try:
                    validate_password(password1, user=self.target_user)
                except ValidationError as error:
                    self.add_error("new_password1", error)

        if admin_password and not self.admin_user.check_password(
            admin_password
        ):
            self.add_error(
                "admin_password",
                "The Admin password is incorrect.",
            )

        return cleaned_data

    def save(self):
        if not self.is_valid():
            raise ValueError("Cannot save an invalid credential form.")

        user = self.target_user
        username = self.cleaned_data.get("new_username", "").strip()
        password = self.cleaned_data.get("new_password1")

        if username:
            user.username = username

        if password:
            user.set_password(password)

        user.save()
        return user
