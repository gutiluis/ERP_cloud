# use existing flask-login session
from flask import redirect, request, url_for
from flask_login import current_user
from flask_admin import Admin, AdminIndexView


class SecureAdminIndexView(AdminIndexView):

    def is_accessible(self):
        return current_user.is_authenticated

    def inaccessible_callback(self, name, **kwargs):
        return redirect(
            url_for("auth.login", next=request.url)
        )


def init_admin(app):
    admin = Admin(
        name="ERP Administration",
        index_view=SecureAdminIndexView(
            name="Dashboard",
            endpoint="admin",
            url="/admin",
            template="admin/dashboard.html",
        ),
    )

    admin.init_app(app)

    return admin
