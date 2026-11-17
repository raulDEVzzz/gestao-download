// Sidebar toggle
document.addEventListener('DOMContentLoaded', function () {
    const toggleBtn = document.getElementById('sidebarToggle');
    const sidebar = document.getElementById('sidebar-wrapper');

    if (toggleBtn && sidebar) {
        toggleBtn.addEventListener('click', function () {
            sidebar.classList.toggle('collapsed');
            toggleBtn.setAttribute(
                'aria-expanded',
                sidebar.classList.contains('collapsed') ? 'false' : 'true'
            );
        });
    }

    // Auto-dismiss alerts after 4s
    setTimeout(function () {
        document.querySelectorAll('.alert.alert-success, .alert.alert-info').forEach(function (el) {
            const bsAlert = bootstrap.Alert.getOrCreateInstance(el);
            if (bsAlert) bsAlert.close();
        });
    }, 4000);

    const cepInput = document.getElementById('id_cep');
    let cepConfirmado = '';
    const cepButton = document.getElementById('buscar-cep');
    const cepStatus = document.getElementById('cep-status');
    const campos = ['rua', 'bairro', 'cidade', 'estado'].map(nome => document.getElementById(`id_${nome}`));
    if (cepInput && cepButton && cepStatus && cepButton.dataset.viacepUrl && campos.every(Boolean)) {
        let agendada;
        let atual;
        const viacepUrl = cepButton.dataset.viacepUrl;
        const normalizar = () => cepInput.value.trim().replace(/-/g, '');
        async function buscarEndereco() {
            clearTimeout(agendada);
            cepConfirmado = '';
            cepInput.classList.remove('is-valid');
            const cep = normalizar();
            if (!/^\d{8}$/.test(cep)) {
                cepStatus.textContent = 'Informe um CEP com 8 números.';
                return;
            }
            if (atual) atual.abort();
            const controller = new AbortController();
            atual = controller;
            const anteriores = campos.map(campo => campo.value);
            cepButton.disabled = true;
            cepStatus.textContent = 'Consultando CEP…';
            const timeout = setTimeout(() => controller.abort(), 10000);
            try {
                const response = await fetch(`${viacepUrl}${cep}/json/`, {
                    signal: controller.signal, credentials: 'omit', referrerPolicy: 'no-referrer',
                });
                if (!response.ok) throw new Error('Consulta indisponível');
                const data = await response.json();
                if (controller.signal.aborted || atual !== controller || normalizar() !== cep) return;
                if (data.erro) {
                    cepStatus.textContent = 'CEP não encontrado. Confira o CEP ou preencha os campos manualmente.';
                    return;
                }
                if (typeof data.localidade !== 'string' || typeof data.uf !== 'string') throw new Error('Resposta inválida');
                if (campos.some((campo, i) => campo.value !== anteriores[i])) {
                    cepStatus.textContent = 'Os campos foram editados durante a consulta e foram preservados. Clique em buscar para consultar novamente.';
                    return;
                }
                const valores = [data.logradouro || '', data.bairro || '', data.localidade, data.uf];
                campos.forEach((campo, i) => {
                    campo.value = valores[i];
                    campo.dispatchEvent(new Event('input', { bubbles: true }));
                    campo.dispatchEvent(new Event('change', { bubbles: true }));
                });
                cepInput.value = `${cep.slice(0, 5)}-${cep.slice(5)}`;
                cepConfirmado = cep;
                cepInput.classList.remove('is-invalid');
                cepInput.classList.add('is-valid');
                cepInput.dispatchEvent(new Event('change', { bubbles: true }));
                cepStatus.textContent = data.logradouro
                    ? 'Endereço preenchido. Confira os dados e informe o número.'
                    : 'Cidade e estado preenchidos. Complete a rua, o bairro e o número.';
            } catch (error) {
                if (atual === controller && normalizar() === cep) {
                    cepStatus.textContent = 'Não foi possível consultar o CEP. Tente novamente ou preencha os campos manualmente.';
                }
            } finally {
                clearTimeout(timeout);
                if (atual === controller) { atual = null; cepButton.disabled = false; }
            }
        }
        cepInput.addEventListener('input', function () {
            clearTimeout(agendada);
            cepConfirmado = '';
            cepInput.classList.remove('is-valid');
            if (atual) atual.abort();
            if (/^\d{8}$/.test(normalizar())) {
                cepStatus.textContent = 'Preparando consulta…';
                agendada = setTimeout(buscarEndereco, 400);
            } else {
                cepStatus.textContent = 'Digite os 8 números do CEP.';
            }
        });
        cepButton.addEventListener('click', buscarEndereco);
        cepInput.addEventListener('keydown', function (event) {
            if (event.key === 'Enter') { event.preventDefault(); buscarEndereco(); }
        });
    }

    const cpfInput = document.getElementById('id_cpf');
    const cpfStatus = document.getElementById('cpf-status');
    if (cpfInput && cpfStatus) {
        function formatarCPF(valor) {
            return valor.replace(/\D/g, '').slice(0, 11)
                .replace(/^(\d{3})(\d)/, '$1.$2')
                .replace(/^(\d{3}\.\d{3})(\d)/, '$1.$2')
                .replace(/^(\d{3}\.\d{3}\.\d{3})(\d)/, '$1-$2');
        }
        function validarCPF() {
            const numeros = cpfInput.value.replace(/[.\-]/g, '').trim();
            let valido = /^[0-9]{11}$/.test(numeros) && !/^(\d)\1{10}$/.test(numeros);
            if (valido) {
                for (const tamanho of [9, 10]) {
                    let soma = 0;
                    for (let i = 0; i < tamanho; i++) soma += Number(numeros[i]) * (tamanho + 1 - i);
                    const resto = soma % 11;
                    if (Number(numeros[tamanho]) !== (resto < 2 ? 0 : 11 - resto)) valido = false;
                }
            }
            const vazio = !cpfInput.value.trim();
            const completo = numeros.length >= 11;
            cpfInput.setCustomValidity(vazio || valido ? '' : 'CPF inválido. Informe os 11 números e confira os dígitos.');
            cpfInput.classList.toggle('is-invalid', !vazio && completo && !valido);
            cpfInput.classList.toggle('is-valid', !vazio && valido);
            cpfInput.setAttribute('aria-invalid', String(!vazio && !valido));
            cpfStatus.textContent = vazio || valido ? '' : completo ? 'CPF inválido. Confira os números.' : 'Informe os 11 números do CPF.';
        }
        cpfInput.addEventListener('input', function (event) {
            if (!event.inputType || !event.inputType.startsWith('delete')) {
                const antes = cpfInput.value.slice(0, cpfInput.selectionStart).replace(/\D/g, '').length;
                cpfInput.value = formatarCPF(cpfInput.value);
                let posicao = 0, contagem = 0;
                while (posicao < cpfInput.value.length && contagem < antes) {
                    if (/\d/.test(cpfInput.value[posicao])) contagem++;
                    posicao++;
                }
                cpfInput.setSelectionRange(posicao, posicao);
            }
            validarCPF();
        });
        cpfInput.addEventListener('blur', function () {
            cpfInput.value = formatarCPF(cpfInput.value);
            validarCPF();
        });
        if (/^\d{11}$/.test(cpfInput.value)) cpfInput.value = formatarCPF(cpfInput.value);
        validarCPF();
    }

    function formatarTelefone(valor) {
        const numeros = valor.replace(/\D/g, '').slice(0, 11);
        if (!numeros) return '';
        if (numeros.length <= 2) return `(${numeros}`;
        const ddd = numeros.slice(0, 2);
        const local = numeros.slice(2);
        const tamanhoPrefixo = numeros.length === 11 ? 5 : 4;
        return `(${ddd}) ${local.slice(0, tamanhoPrefixo)}` +
            (local.length > tamanhoPrefixo ? `-${local.slice(tamanhoPrefixo)}` : '');
    }
    ['id_telefone', 'id_telefone_responsavel'].forEach(id => {
        const campo = document.getElementById(id);
        if (!campo) return;
        campo.addEventListener('input', function (event) {
            if (event.inputType && event.inputType.startsWith('delete')) return;
            const cursor = campo.selectionStart;
            const digitosAntes = campo.value.slice(0, cursor).replace(/\D/g, '').length;
            campo.value = formatarTelefone(campo.value);
            let posicao = 0;
            let contagem = 0;
            while (posicao < campo.value.length && contagem < digitosAntes) {
                if (/\d/.test(campo.value[posicao])) contagem++;
                posicao++;
            }
            campo.setSelectionRange(posicao, posicao);
        });
        campo.addEventListener('blur', () => { campo.value = formatarTelefone(campo.value); });
        if (/^\d{10,11}$/.test(campo.value)) campo.value = formatarTelefone(campo.value);
    });

    const nascimentoInput = document.getElementById('id_data_nascimento');
    if (nascimentoInput && nascimentoInput.type === 'text') {
        nascimentoInput.addEventListener('input', function (event) {
            if (event.inputType && event.inputType.startsWith('delete')) return;
            const numeros = nascimentoInput.value.replace(/\D/g, '').slice(0, 8);
            nascimentoInput.value = [numeros.slice(0, 2), numeros.slice(2, 4), numeros.slice(4)].filter(Boolean).join('/');
        });
    }
    const fotoInput = document.getElementById('id_foto');
    const fotoNome = document.getElementById('foto-nome');
    if (fotoInput && fotoNome) {
        const original = fotoNome.textContent;
        fotoInput.addEventListener('change', function () {
            fotoNome.textContent = fotoInput.files.length ? fotoInput.files[0].name : original;
            fotoNome.title = fotoNome.textContent;
        });
    }

    const patientPage = document.querySelector('.patient-form-page');
    if (patientPage) {
        const camposValidaveis = patientPage.querySelectorAll('input.form-control:not([type="file"]), select.form-select, textarea.form-control');
        camposValidaveis.forEach(campo => {
            if (campo.id === 'id_cpf') return;
            function atualizarValidacao(mostrarErro = false) {
                const valor = campo.value.trim();
                let mensagem = '';
                if (valor && ['id_telefone', 'id_telefone_responsavel'].includes(campo.id)) {
                    const numeros = valor.replace(/\D/g, '');
                    if (!/^\d{10,11}$/.test(numeros)) mensagem = 'Informe o DDD e o telefone com 10 ou 11 números.';
                }
                if (valor && campo.id === 'id_cep' && !/^\d{5}-?\d{3}$/.test(valor)) {
                    mensagem = 'Informe um CEP com 8 números.';
                }
                if (valor && campo.id === 'id_data_nascimento') {
                    const partes = valor.match(/^(\d{2})\/(\d{2})\/(\d{4})$/);
                    if (!partes) {
                        mensagem = 'Informe a data no formato dd/mm/aaaa.';
                    } else {
                        const dia = Number(partes[1]), mes = Number(partes[2]), ano = Number(partes[3]);
                        const data = new Date(0);
                        data.setFullYear(ano, mes - 1, dia);
                        data.setHours(0, 0, 0, 0);
                        const hoje = new Date();
                        hoje.setHours(0, 0, 0, 0);
                        if (ano < 1 || data.getFullYear() !== ano || data.getMonth() !== mes - 1 || data.getDate() !== dia || data > hoje) {
                            mensagem = 'Informe uma data de nascimento válida, sem data futura.';
                        }
                    }
                }
                campo.setCustomValidity(mensagem);
                const valido = Boolean(valor) && campo.validity.valid;
                const mostrarCheck = campo.type === 'email' ||
                    (campo.id === 'id_cep' && cepConfirmado !== '' && valor.replace(/-/g, '') === cepConfirmado);
                campo.classList.toggle('is-valid', valido && mostrarCheck);
                const invalido = mostrarErro && !campo.validity.valid;
                campo.classList.toggle('is-invalid', invalido);
                campo.setAttribute('aria-invalid', String(invalido));
            }
            campo.addEventListener('input', () => atualizarValidacao());
            campo.addEventListener('change', () => atualizarValidacao());
            campo.addEventListener('blur', () => atualizarValidacao(true));
            atualizarValidacao();
        });
    }

    // Mostrar/ocultar campo especialidade baseado no perfil
    const perfilSelect = document.getElementById('id_perfil');
    const especialidadeGroup = document.getElementById('especialidade-group');
    const registroGroup = document.getElementById('registro-group');

    if (perfilSelect && especialidadeGroup) {
        function toggleEspecialidade() {
            const show = perfilSelect.value === 'profissional';
            especialidadeGroup.style.display = show ? '' : 'none';
            if (registroGroup) registroGroup.style.display = show ? '' : 'none';
        }
        perfilSelect.addEventListener('change', toggleEspecialidade);
        toggleEspecialidade();
    }
});
