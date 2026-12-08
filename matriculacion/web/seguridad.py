from matriculacion.dominio import Actor, Rol


def actor_de_usuario(usuario) -> Actor:
    """Obtiene el actor de la sesión y de sus grupos registrados en Django."""
    if not usuario.is_authenticated or not usuario.is_active:
        raise PermissionError("Se requiere una sesión activa.")

    nombres = usuario.groups.filter(name__in=[rol.value for rol in Rol]).values_list("name", flat=True)
    return Actor(str(usuario.pk), frozenset(Rol(nombre) for nombre in nombres))
