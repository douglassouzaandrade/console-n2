from django.contrib import admin

from .models import Capacidade, Cota, Imagem, Instancia, Perfil, Transicao


@admin.register(Imagem)
class ImagemAdmin(admin.ModelAdmin):
    list_display = ("codigo", "nome", "versao", "vm_base", "snapshot", "ativa")


@admin.register(Perfil)
class PerfilAdmin(admin.ModelAdmin):
    list_display = ("codigo", "nome", "cpus", "memoria_mb", "ativo")


@admin.register(Capacidade)
class CapacidadeAdmin(admin.ModelAdmin):
    list_display = ("max_ativas", "cpus_reservaveis", "memoria_reservavel_mb", "max_registradas")
    exclude = ("contador",)


@admin.register(Cota)
class CotaAdmin(admin.ModelAdmin):
    list_display = ("usuario", "max_instancias", "max_memoria_mb")


@admin.register(Instancia)
class InstanciaAdmin(admin.ModelAdmin):
    list_display = ("nome", "proprietario", "estado", "cpus", "memoria_mb", "ip", "criada")
    readonly_fields = [f.name for f in Instancia._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Transicao)
class TransicaoAdmin(admin.ModelAdmin):
    list_display = ("instante", "instancia", "de", "para", "usuario")
    readonly_fields = [f.name for f in Transicao._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
