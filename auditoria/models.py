from django.conf import settings
from django.db import models

from core.models import RegistroImutavelManager
from pacientes.models import Paciente


class LogAuditoria(models.Model):
    objects = RegistroImutavelManager()

    ACAO_PRONTUARIO_VISUALIZADO = 'prontuario_visualizado'
    ACAO_PRONTUARIO_CRIADO = 'prontuario_criado'
    ACAO_PRONTUARIO_EDITADO = 'prontuario_editado'
    ACAO_PRONTUARIO_RESTAURADO = 'prontuario_restaurado'
    ACAO_RELATORIO_GERADO = 'relatorio_gerado'
    ACAO_ANEXO_BAIXADO = 'anexo_baixado'
    ACAO_ANEXO_ADICIONADO = 'anexo_adicionado'
    ACAO_ANEXO_REMOVIDO = 'anexo_removido'
    ACAO_VINCULO_SOLICITADO = 'vinculo_solicitado'
    ACAO_VINCULO_APROVADO = 'vinculo_aprovado'
    ACAO_VINCULO_RECUSADO = 'vinculo_recusado'
    ACAO_LOGIN_SUCESSO = 'login_sucesso'
    ACAO_LOGIN_FALHA = 'login_falha'
    ACAO_LOGOUT = 'logout'
    ACAO_USUARIO_SENHA_REDEFINIDA = 'usuario_senha_redefinida'
    ACAO_USUARIO_CRIADO = 'usuario_criado'
    ACAO_USUARIO_EDITADO = 'usuario_editado'
    ACAO_USUARIO_DESATIVADO = 'usuario_desativado'
    ACAO_USUARIO_REATIVADO = 'usuario_reativado'
    ACAO_PACIENTE_CRIADO = 'paciente_criado'
    ACAO_PACIENTE_EDITADO = 'paciente_editado'
    ACAO_PACIENTE_ARQUIVADO = 'paciente_arquivado'
    ACAO_PACIENTE_REATIVADO = 'paciente_reativado'
    ACAO_PROJETO_CRIADO = 'projeto_criado'
    ACAO_PROJETO_EDITADO = 'projeto_editado'
    ACAO_PROJETO_DESATIVADO = 'projeto_desativado'
    ACAO_PROJETO_REATIVADO = 'projeto_reativado'
    ACAO_CONTRIBUICAO_CRIADA = 'contribuicao_criada'
    ACAO_CONTRIBUICAO_EDITADA = 'contribuicao_editada'
    ACAO_CONTRIBUICAO_CANCELADA = 'contribuicao_cancelada'
    ACAO_DESPESA_REGISTRADA = 'despesa_registrada'
    ACAO_DESPESA_EDITADA = 'despesa_editada'
    ACAO_DESPESA_CANCELADA = 'despesa_cancelada'
    ACAO_PARCEIRO_CRIADO = 'parceiro_criado'
    ACAO_PARCEIRO_EDITADO = 'parceiro_editado'
    ACAO_PARCEIRO_DESATIVADO = 'parceiro_desativado'
    ACAO_PARCEIRO_REATIVADO = 'parceiro_reativado'
    ACAO_CHOICES = [
        (ACAO_PRONTUARIO_VISUALIZADO, 'Prontuário visualizado'),
        (ACAO_PRONTUARIO_CRIADO, 'Prontuário criado'),
        (ACAO_PRONTUARIO_EDITADO, 'Prontuário editado'),
        (ACAO_PRONTUARIO_RESTAURADO, 'Prontuário restaurado'),
        (ACAO_RELATORIO_GERADO, 'Relatório gerado'),
        (ACAO_ANEXO_BAIXADO, 'Anexo baixado'),
        (ACAO_ANEXO_ADICIONADO, 'Anexo adicionado'),
        (ACAO_ANEXO_REMOVIDO, 'Anexo removido'),
        (ACAO_VINCULO_SOLICITADO, 'Vínculo solicitado'),
        (ACAO_VINCULO_APROVADO, 'Vínculo aprovado'),
        (ACAO_VINCULO_RECUSADO, 'Vínculo recusado'),
        (ACAO_LOGIN_SUCESSO, 'Login com sucesso'),
        (ACAO_LOGIN_FALHA, 'Falha de login'),
        (ACAO_LOGOUT, 'Logout'),
        (ACAO_USUARIO_SENHA_REDEFINIDA, 'Senha de usuário redefinida'),
        (ACAO_USUARIO_CRIADO, 'Usuário criado'),
        (ACAO_USUARIO_EDITADO, 'Usuário editado'),
        (ACAO_USUARIO_DESATIVADO, 'Usuário desativado'),
        (ACAO_USUARIO_REATIVADO, 'Usuário reativado'),
        (ACAO_PACIENTE_CRIADO, 'Paciente criado'),
        (ACAO_PACIENTE_EDITADO, 'Paciente editado'),
        (ACAO_PACIENTE_ARQUIVADO, 'Paciente arquivado'),
        (ACAO_PACIENTE_REATIVADO, 'Paciente reativado'),
        (ACAO_PROJETO_CRIADO, 'Projeto criado'),
        (ACAO_PROJETO_EDITADO, 'Projeto editado'),
        (ACAO_PROJETO_DESATIVADO, 'Projeto desativado'),
        (ACAO_PROJETO_REATIVADO, 'Projeto reativado'),
        (ACAO_CONTRIBUICAO_CRIADA, 'Contribuição criada'),
        (ACAO_CONTRIBUICAO_EDITADA, 'Contribuição editada'),
        (ACAO_CONTRIBUICAO_CANCELADA, 'Contribuição cancelada'),
        (ACAO_DESPESA_REGISTRADA, 'Despesa registrada'),
        (ACAO_DESPESA_EDITADA, 'Despesa editada'),
        (ACAO_DESPESA_CANCELADA, 'Despesa cancelada'),
        (ACAO_PARCEIRO_CRIADO, 'Parceiro criado'),
        (ACAO_PARCEIRO_EDITADO, 'Parceiro editado'),
        (ACAO_PARCEIRO_DESATIVADO, 'Parceiro desativado'),
        (ACAO_PARCEIRO_REATIVADO, 'Parceiro reativado'),
    ]

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='logs_auditoria',
        verbose_name='Usuário',
    )
    usuario_identificador = models.CharField(
        max_length=150,
        blank=True,
        default='',
        verbose_name='Identificador do usuário',
        help_text='Username do usuário no momento do evento.',
    )
    usuario_nome = models.CharField(
        max_length=301,
        blank=True,
        default='',
        verbose_name='Nome do usuário',
        help_text='Nome do usuário no momento do evento.',
    )
    acao = models.CharField(max_length=30, choices=ACAO_CHOICES, verbose_name='Ação')
    paciente = models.ForeignKey(
        Paciente,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='logs_auditoria',
        verbose_name='Paciente',
    )
    paciente_identificador = models.CharField(
        max_length=32,
        blank=True,
        default='',
        verbose_name='Identificador do paciente',
        help_text='ID do paciente no momento do evento.',
    )
    paciente_nome = models.CharField(
        max_length=200,
        blank=True,
        default='',
        verbose_name='Nome do paciente',
        help_text='Nome do paciente no momento do evento.',
    )
    detalhes = models.JSONField(default=dict, blank=True, verbose_name='Detalhes')
    ip = models.CharField(max_length=45, blank=True, verbose_name='IP')
    criado_em = models.DateTimeField(auto_now_add=True, verbose_name='Criado em')

    class Meta:
        verbose_name = 'Log de auditoria'
        verbose_name_plural = 'Logs de auditoria'
        ordering = ['-criado_em', '-pk']
        indexes = [
            models.Index(fields=['criado_em'], name='auditoria_criado_idx'),
            models.Index(fields=['usuario'], name='auditoria_usuario_idx'),
            models.Index(fields=['acao'], name='auditoria_acao_idx'),
        ]

    def __str__(self):
        return f'{self.get_acao_display()} — {self.criado_em:%d/%m/%Y %H:%M}'

    @property
    def usuario_exibicao(self):
        if self.usuario_id:
            return self.usuario.nome_completo
        return self.usuario_nome or self.usuario_identificador or '—'

    @property
    def paciente_exibicao(self):
        if self.paciente_id:
            return self.paciente.nome
        return self.paciente_nome or self.paciente_identificador or '—'

    def _gravar_snapshots(self):
        """Preserva a identificação mesmo se o vínculo for removido depois."""
        if self.usuario_id:
            self.usuario_identificador = self.usuario.username
            self.usuario_nome = self.usuario.nome_completo
        if self.paciente_id:
            self.paciente_identificador = str(self.paciente_id)
            self.paciente_nome = self.paciente.nome

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError('Logs de auditoria são imutáveis.')
        self._gravar_snapshots()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError('Logs de auditoria não podem ser excluídos.')
